from abc import ABC, abstractmethod

from src.domain.events import UniversalEvent
from src.orchestration_engine.contracts import CustomExecutionHandler


class BaseOrchestrator(ABC):
    """
    智能体编排器的抽象基类 (Abstract Base Class)。
    """

    @abstractmethod
    def register_handler(self, handler: CustomExecutionHandler) -> None:
        """注册自定义执行逻辑。"""
        raise NotImplementedError

    @abstractmethod
    def run(self) -> None:
        """启动编排引擎运行内核。"""
        raise NotImplementedError

    @abstractmethod
    def execute(self, event: UniversalEvent) -> None:
        """
        执行单次智能体编排任务。
        """
        raise NotImplementedError

    @abstractmethod
    async def execute_async(self, event: UniversalEvent) -> None:
        """
        异步执行单次智能体编排任务。
        """
        raise NotImplementedError
