"""阶段2：提示词分层组装（system 字节级一致以便 KV 缓存命中）。

templates/persona.txt + templates/rules.txt → 阶段一/二共用 system；
templates/diagnosis.txt + templates/bar_dictionary.txt → 阶段一 user；
templates/bar_checklist.txt + templates/playbook_P*.txt → 阶段二 user。
契约常量与机器 schema 见 contracts.py。
K线以固定宽度文本表呈现，B1=最新收盘棒，严禁引用 B0；增量模式=4 消息链。
"""
