"""FileMemoryStore — JSONL 长期记忆存储，按 workflow_name 隔离。

每个 workflow 的记忆存储于：
    {base_dir}/.memory/{workflow_name}/memory.jsonl

并发写入由 asyncio.Lock 保护，防止行交错。
"""

import asyncio
import json
import time
from pathlib import Path

import aiofiles


class FileMemoryStore:
    """按 workflow_name 隔离的 JSONL 记忆存储。

    Attributes:
        _path       — 记忆文件路径 (.memory/{workflow_name}/memory.jsonl)
        _write_lock — asyncio.Lock，防止并发写入产生行交错
    """

    def __init__(self, workflow_name: str, base_dir: str = ".") -> None:
        self._path = Path(base_dir) / ".memory" / workflow_name / "memory.jsonl"
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._write_lock = asyncio.Lock()  # 防止并发行交错

    async def write(self, content: str, tags: list[str] | None = None) -> None:
        """追加写入一条记忆，asyncio.Lock 保护并发安全。

        Args:
            content: 记忆内容文本
            tags:    可选标签列表，用于检索过滤
        """
        record = {"content": content, "tags": tags or [], "timestamp": time.time()}
        async with self._write_lock:
            async with aiofiles.open(self._path, "a", encoding="utf-8") as fh:
                await fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    async def search(self, keyword: str, limit: int = 10) -> list[dict]:
        """关键词匹配 content 或 tags，按时间倒序返回最多 limit 条。

        Args:
            keyword: 搜索关键词（大小写不敏感）
            limit:   最多返回条目数，默认 10

        Returns:
            匹配的记忆条目列表，按 timestamp 倒序排列
        """
        if not self._path.exists():
            return []
        results = []
        async with aiofiles.open(self._path, "r", encoding="utf-8") as fh:
            async for line in fh:
                line = line.strip()
                if not line:
                    continue
                try:
                    record = json.loads(line)
                    kw = keyword.lower()
                    if kw in record.get("content", "").lower() or any(
                        kw in t.lower() for t in record.get("tags", [])
                    ):
                        results.append(record)
                except json.JSONDecodeError:
                    continue
        results.sort(key=lambda r: r.get("timestamp", 0), reverse=True)
        return results[:limit]

    async def read_all(self) -> list[dict]:
        """读取全部记忆条目（供 ReflectorAgent 使用）。

        Returns:
            所有记忆条目列表，保留原始顺序（写入时间从早到晚）
        """
        if not self._path.exists():
            return []
        records = []
        async with aiofiles.open(self._path, "r", encoding="utf-8") as fh:
            async for line in fh:
                line = line.strip()
                if line:
                    try:
                        records.append(json.loads(line))
                    except json.JSONDecodeError:
                        continue
        return records
