from dataclasses import dataclass
import src.qfaos.config as Config


@dataclass(frozen=True)
class UniversalEventContent:
    """
    事件内容块 (Event Content Block)。
    
    设计意图：
    为了支持未来多模态消息（如文本、图片、文件混排）而设计的原子内容单元。
    
    Attributes:
        type (str): 内容类型标识，例如 "text", "image", "file"。
        data (str): 文本内容载荷。对于图片或文件可能为空或为辅助描述。
        file_id (str | None): 渠道方（如飞书）提供的文件或图片唯一标识，用于后续介质下载。默认为 None。
    """
    type: str
    data: str
    file_id: str | None = None


@dataclass(frozen=True)
class UniversalEvent:
    """
    系统内部统一的事件防腐层模型 (Universal Event Model)。
    
    设计意图：
    隔离外部渠道（如飞书、钉钉、微信）的异构数据结构。无论外部消息格式多复杂，
    进入编排引擎前均会被解析器归一化为本数据结构。
    
    Attributes:
        timestamp (int): 事件发生的毫秒级时间戳。
        platform (enum): 来源平台标识，例如 "feishu"。
        contents (tuple[UniversalEventContent, ...]): 消息内容块元组，支持富文本/多模态内容组合。
        raw_event (dict[str, object]): 原始事件字典快照，用于 Debug 和兜底排查。
        actor_id (str | None): 系统统一后的主体身份 ID，由网关层在完成身份映射后补齐。
    """
    timestamp: int
    platform: Config.Channel
    contents: tuple[UniversalEventContent, ...]
    raw_event: dict[str, object]
    actor_id: str

    @property
    def text(self) -> str:
        """
        快速提取事件中的首个文本内容。
        
        Returns:
            str: 提取的文本数据，若无则返回空字符串。
        """
        for content in self.contents:
            if content.type == "text":
                return content.data
        return ""
