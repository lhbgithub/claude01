"""Feishu (Lark) document publisher via upload + import API."""

import asyncio
import os
import tempfile
import time
from pathlib import Path

import httpx

from utils.config import FeishuConfig

# API endpoints
AUTH_URL = "https://open.feishu.cn/open-apis/auth/v3/tenant_access_token/internal"
UPLOAD_URL = "https://open.feishu.cn/open-apis/drive/v1/files/upload_all"
IMPORT_URL = "https://open.feishu.cn/open-apis/drive/v1/import_tasks"
IMPORT_STATUS_URL = "https://open.feishu.cn/open-apis/drive/v1/import_tasks/{}"
ROOT_FOLDER_URL = "https://open.feishu.cn/open-apis/drive/explorer/v2/root_folder/meta"


class FeishuPublisher:
    def __init__(self, config: FeishuConfig):
        self.config = config
        self._token: str = ""
        self._token_expires_at: float = 0

    async def publish(self, title: str, markdown_content: str) -> str:
        """
        Full pipeline: auth -> upload file -> create import task -> poll -> return doc URL.
        Returns the Feishu document URL on success.
        """
        token = await self._get_token()

        # Step 1: Upload markdown file
        file_token = await self._upload_file(token, title, markdown_content)

        # Step 2: Create import task (md -> docx)
        ticket = await self._create_import(token, file_token, title)

        # Step 3: Poll until done
        doc_url = await self._poll_import(token, ticket)

        return doc_url

    async def _get_token(self) -> str:
        now = time.time()
        if self._token and now < self._token_expires_at - 60:
            return self._token

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                AUTH_URL,
                json={
                    "app_id": self.config.app_id,
                    "app_secret": self.config.app_secret,
                },
            )
            if resp.status_code != 200:
                raise RuntimeError(f"飞书认证失败: HTTP {resp.status_code}")

            data = resp.json()
            if data.get("code") != 0:
                raise RuntimeError(f"飞书认证失败: {data.get('msg', 'unknown error')}")

            self._token = data["tenant_access_token"]
            self._token_expires_at = now + data.get("expire", 7200)
            return self._token

    async def _get_root_folder(self, token: str) -> str:
        """Fetch the root folder token of My Drive."""
        async with httpx.AsyncClient(timeout=10) as client:
            try:
                resp = await client.get(
                    ROOT_FOLDER_URL,
                    headers={"Authorization": f"Bearer {token}"},
                )
                if resp.status_code == 200:
                    data = resp.json()
                    if data.get("code") == 0:
                        return data.get("data", {}).get("token", "")
            except Exception:
                pass
        return ""

    async def _upload_file(self, token: str, title: str, content: str) -> str:
        tmp_path = Path(tempfile.gettempdir()) / f"hotspot_article_{int(time.time())}.md"
        try:
            tmp_path.write_text(content, encoding="utf-8")
            file_size = tmp_path.stat().st_size

            form_fields = {
                "file_name": f"{title[:30].strip()}.md",
                "parent_type": "explorer",
                "size": str(file_size),
            }
            # Only include parent_node if a folder is configured, otherwise omit it
            if self.config.folder_token:
                form_fields["parent_node"] = self.config.folder_token

            async with httpx.AsyncClient(timeout=30) as client:
                with open(tmp_path, "rb") as f:
                    resp = await client.post(
                        UPLOAD_URL,
                        headers={"Authorization": f"Bearer {token}"},
                        data=form_fields,
                        files={"file": f},
                    )

                if resp.status_code != 200:
                    body = resp.text[:500]
                    raise RuntimeError(f"飞书文件上传失败: HTTP {resp.status_code}\n响应: {body}")

                data = resp.json()
                if data.get("code") != 0:
                    raise RuntimeError(f"飞书文件上传失败: code={data.get('code')} msg={data.get('msg', 'unknown')}")

                file_token = data.get("data", {}).get("file_token", "")
                if not file_token:
                    raise RuntimeError("飞书文件上传成功但未返回 file_token")
                return file_token
        finally:
            if tmp_path.exists():
                tmp_path.unlink()

    async def _create_import(self, token: str, file_token: str, title: str) -> str:
        mount_key = self.config.folder_token or await self._get_root_folder(token)
        if not mount_key:
            raise RuntimeError(
                "无法获取飞书云盘目录，请在 config.yaml 中填写 folder_token，"
                "或确保飞书应用已添加 drive:drive 权限"
            )
        body = {
            "file_extension": "md",
            "file_token": file_token,
            "type": "docx",
            "file_name": title[:50],
            "point": {
                "mount_type": "1",
                "mount_key": mount_key,
            },
        }

        async with httpx.AsyncClient(timeout=15) as client:
            resp = await client.post(
                IMPORT_URL,
                headers={"Authorization": f"Bearer {token}"},
                json=body,
            )
            if resp.status_code != 200:
                body = resp.text[:500]
                raise RuntimeError(f"飞书导入任务创建失败: HTTP {resp.status_code}\n响应: {body}")

            data = resp.json()
            if data.get("code") != 0:
                raise RuntimeError(f"飞书导入任务创建失败: code={data.get('code')} msg={data.get('msg', 'unknown')}")

            ticket = data.get("data", {}).get("ticket", "")
            if not ticket:
                raise RuntimeError("导入任务创建成功但未返回 ticket")
            return ticket

    async def _poll_import(self, token: str, ticket: str) -> str:
        async with httpx.AsyncClient(timeout=15) as client:
            for attempt in range(30):
                await asyncio.sleep(2)
                resp = await client.get(
                    IMPORT_STATUS_URL.format(ticket),
                    headers={"Authorization": f"Bearer {token}"},
                )
                if resp.status_code != 200:
                    continue

                data = resp.json()
                if data.get("code") != 0:
                    continue

                inner = data.get("data", {})
                result = inner.get("result", {})

                # The API returns "result" directly when done (no job_status field)
                if result:
                    url = result.get("url", "")
                    if url:
                        return url
                    doc_token = result.get("token", "")
                    if doc_token:
                        return f"https://bytedance.feishu.cn/docx/{doc_token}"

                # If job_status is present, check it
                job_status = inner.get("job_status")
                if job_status is not None:
                    try:
                        job_status = int(job_status)
                    except (ValueError, TypeError):
                        pass
                    if job_status == 2:
                        raise RuntimeError(f"飞书导入任务失败: {inner}")

                if attempt == 0:
                    print(f"  [poll] keys={list(inner.keys())}")

        raise TimeoutError(f"飞书导入任务超时(60s)，手动查询 ticket={ticket}")
