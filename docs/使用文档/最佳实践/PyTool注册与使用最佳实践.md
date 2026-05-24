## PyTool注册与使用最佳实践

在 QFAOS (秋风智能体操作系统) 中，将 Python 函数或类方法转化为 Agent 可调用的工具（PyTool）是一项核心操作。根据工具的复杂程度和组织方式，QFAOS 提供了三种推荐的注册方案。

### 方案一：随用随记 (Inline Registration)

如果你在定义 Agent 的同一个文件中编写简单的工具函数，推荐使用 `agent.pytool()` 装饰器。这种方式在修饰函数的同时会自动完成注册。

**适用场景**：工具函数数量少、逻辑简单，且仅服务于当前 Agent 实例。

**代码示例**：
```python
from qfaos import QFAOS
from typing import Annotated
from pydantic import Field

agent = QFAOS()

# 直接在定义时完成注册
@agent.pytool(id="get_time")
def get_current_time(timezone: Annotated[str, Field(description="时区，如 UTC+8")] = "UTC+8") -> str:
    """获取当前系统时间。"""
    import datetime
    return f"当前时间是: {datetime.datetime.now()}"
```

---

### 方案二：定义与注册分离 (Decoupled Registration)

当你的工具函数定义在独立的文件中，或者需要在 Agent 实例化之前就准备好工具时，推荐使用静态装饰器 `@qfaos_pytool` 配合 `agent.register_pytool()`。

**适用场景**：工具实现较复杂、数量较多，或希望工具函数能在多个不同的 Agent 之间复用。

**代码示例**：
```python
# tools_library.py
from qfaos import qfaos_pytool
from typing import Annotated
from pydantic import Field

@qfaos_pytool(id="calculator")
def advanced_calculator(
    expression: Annotated[str, Field(description="数学表达式，如 1 + (2 * 3)")]
) -> float:
    """执行复杂的数学运算。"""
    return float(eval(expression))

# main.py
from qfaos import QFAOS
from tools_library import advanced_calculator

agent = QFAOS()
# 显式注册已标记的函数
agent.register_pytool(advanced_calculator)
```

---

### 方案三：类实例批量注册 (Instance-based Registration)

如果你需要工具维护内部状态（如 API 密钥、数据库连接池），或者多个工具函数之间有紧密的逻辑关联，推荐使用类封装，并配合 `agent.register_pytool_instance()`。

**适用场景**：工具需要持久化状态、配置信息，或者是一组高度关联的功能集合。

**代码示例**：
```python
from qfaos import QFAOS, qfaos_pytool
from typing import Annotated
from pydantic import Field

class SearchToolSuite:
    def __init__(self, api_key: str):
        self.api_key = api_key  # 内部状态

    @qfaos_pytool(id="web_search")
    def search(self, query: Annotated[str, Field(description="搜索关键词")]) -> list[str]:
        """调用外部 API 进行网页搜索。"""
        # 使用 self.api_key 执行搜索逻辑
        return [f"关于 {query} 的搜索结果..."]

agent = QFAOS()
# 实例化工具类
search_service = SearchToolSuite(api_key="sk-xxxxxx")
# 批量扫描并注册实例中所有带标记的方法
agent.register_pytool_instance(search_service)
```

---

### 实用推荐与对比

为了保持代码的可维护性和清晰度，请参考下表选择最合适的方案：

| 方案 | 核心接口 | 优势 | 推荐使用场景 |
| :--- | :--- | :--- | :--- |
| **方案一** | `@agent.pytool` | 代码紧凑，开发效率极高 | 工具函数**数量少且逻辑简单**时首选。 |
| **方案二** | `register_pytool` | 模块化程度高，易于跨文件复用 | 工具实现**逻辑复杂、数量较多**时建议采用。 |
| **方案三** | `register_pytool_instance` | 支持状态维护，逻辑解耦彻底 | 工具需要**额外状态、配置**或**关联紧密**时建议采用。 |
