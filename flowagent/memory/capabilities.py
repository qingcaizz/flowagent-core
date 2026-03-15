"""CapabilitiesManager — .flowagent/capabilities.md 原子分区读写。

区域格式：
    ## Section Title

    内容内容内容

原子写入：tempfile.NamedTemporaryFile(newline='\\n') + os.replace()
确保进程中断不产生半写文件，并强制 LF 换行规避 Windows CRLF 问题。
"""

import os
import tempfile
from pathlib import Path


class CapabilitiesManager:
    """管理 .flowagent/capabilities.md 的分区原子读写。

    区域格式：## Section Title\\n\\n内容\\n
    原子写入：tempfile.NamedTemporaryFile(newline='\\n') + os.replace()

    Example::

        caps = CapabilitiesManager(base_dir=".")
        caps.update_section("LLM Patterns", "Uses GPT-4o for classification.")
        matches = caps.search("gpt")
    """

    def __init__(self, base_dir: str = ".") -> None:
        self._path = Path(base_dir) / ".flowagent" / "capabilities.md"
        self._path.parent.mkdir(parents=True, exist_ok=True)

    def read(self) -> str:
        """读取全部内容，统一规范化为 LF 换行。

        Returns:
            文件全部文本内容；文件不存在时返回空字符串
        """
        if not self._path.exists():
            return ""
        content = self._path.read_text(encoding="utf-8")
        return content.replace("\r\n", "\n")  # 跨平台 Windows CRLF 规范化

    def update_section(self, section_title: str, new_content: str) -> None:
        """原子更新或创建一个 ## Section 区域。

        若区域已存在，替换其内容直到下一个 ## 标题（或文件末尾）；
        若不存在，追加新区域到文件末尾。
        使用 tempfile + os.replace() 保证原子性。

        Args:
            section_title: 区域标题（不含 ## 前缀）
            new_content:   区域的新内容文本
        """
        current = self.read()
        marker = f"## {section_title}"

        if marker in current:
            start = current.index(marker)
            next_section = current.find("\n## ", start + 1)
            if next_section == -1:
                new_text = current[:start] + f"{marker}\n\n{new_content}\n"
            else:
                new_text = (
                    current[:start]
                    + f"{marker}\n\n{new_content}\n\n"
                    + current[next_section + 1:]
                )
        else:
            sep = "\n\n" if current and not current.endswith("\n\n") else ""
            new_text = current + sep + f"{marker}\n\n{new_content}\n"

        # 原子写入：同目录临时文件 + os.replace（POSIX rename(2) 语义）
        tmp_dir = self._path.parent
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            newline="\n",     # 强制 LF，跨平台一致（规避 Windows CRLF 问题）
            dir=tmp_dir,
            delete=False,
            suffix=".tmp",
        ) as tmp:
            tmp.write(new_text)
            tmp_path = tmp.name

        os.replace(tmp_path, self._path)

    def search(self, keyword: str) -> list[str]:
        """按关键词返回匹配的行列表（大小写不敏感）。

        Args:
            keyword: 搜索关键词

        Returns:
            包含关键词的行列表（原始大小写保留）
        """
        content = self.read()
        kw_lower = keyword.lower()
        return [line for line in content.splitlines() if kw_lower in line.lower()]
