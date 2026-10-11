"""阶段2：分级重试 + 反作弊。

SYNTAX/MISSING/NO_JSON → retry_max(3)；SEMANTIC → retry_max_semantic(1)；QUOTA → 永不。
NO_RETRY 前缀（实测防模型硬凑价格）：expect:、rules:P14。
反作弊：重试成功后比对不可变字段（direction/regime），豁免=增量声明/程序节点/
反馈明确要求修复的字段；违规 → 立即失败且不再重试。
"""
