# API 总览

本目录由 QFAOS 自动文档工具生成，内容直接来自显式文档装饰器、类型注解和字段描述。

## 分组索引

- [核心类](./02_核心类.md)
  - `QFAOS`: `src.qfaos.qfaos.QFAOS`
  - `register_security_primitive`: `src.qfaos.qfaos.QFAOS.register_security_primitive`
  - `custom_execute`: `src.qfaos.qfaos.QFAOS.custom_execute`
  - `set_session_id_resolver`: `src.qfaos.qfaos.QFAOS.set_session_id_resolver`
  - `delete_actor`: `src.qfaos.qfaos.QFAOS.delete_actor`
  - `delete_session`: `src.qfaos.qfaos.QFAOS.delete_session`
  - `run`: `src.qfaos.qfaos.QFAOS.run`
  - `send_req`: `src.qfaos.qfaos.QFAOS.send_req`
- [执行上下文](./03_执行上下文.md)
  - `SessionExecutionContext`: `src.orchestration_engine.context.execution_context.SessionExecutionContext`
  - `set_model_config`: `src.orchestration_engine.context.execution_context.SessionExecutionContext.set_model_config`
  - `model_ask`: `src.orchestration_engine.context.execution_context.SessionExecutionContext.model_ask`
  - `send_message`: `src.orchestration_engine.context.execution_context.SessionExecutionContext.send_message`
  - `ExecutionContext`: `src.orchestration_engine.context.execution_context.ExecutionContext`
  - `get_session_ctx`: `src.orchestration_engine.context.execution_context.ExecutionContext.get_session_ctx`
  - `RuntimeContext`: `src.orchestration_engine.context.runtime_context.RuntimeContext`
- [配置类](./04_配置类.md)
  - `QFAConfig`: `src.qfaos.config.QFAConfig`
  - `Config.channel.HTTP`: `src.qfaos.config.channel.http.HTTP`
  - `Config.channel.Feishu`: `src.qfaos.config.channel.feishu.Feishu`
  - `Config.model.LitellmProvider`: `src.qfaos.config.model.LitellmProvider`
  - `Config.model.OpenaiSdkProvider`: `src.qfaos.config.model.OpenaiSdkProvider`
  - `ModelRepairConfig`: `src.qfaos.config.model.ModelRepairConfig`
  - `Config.model.litellm.LitellmMinimaxConfig`: `src.qfaos.config.model.litellm.LitellmMinimaxConfig`
  - `Config.model.litellm.MiniMax`: `src.qfaos.config.model.litellm.MiniMax`
  - `Config.model.litellm.LitellmCustomConfig`: `src.qfaos.config.model.litellm.LitellmCustomConfig`
  - `Config.model.litellm.Custom`: `src.qfaos.config.model.litellm.Custom`
  - `Config.model.openai_sdk.OpenaiSdkClientConfig`: `src.qfaos.config.model.openai_sdk.OpenaiSdkClientConfig`
  - `Config.model.openai_sdk.Client`: `src.qfaos.config.model.openai_sdk.Client`
  - `Config.model.openai_sdk.OpenaiSdkDeepseekThinkingConfig`: `src.qfaos.config.model.openai_sdk.OpenaiSdkDeepseekThinkingConfig`
  - `Config.model.openai_sdk.OpenaiSdkDeepseekNamedFunctionConfig`: `src.qfaos.config.model.openai_sdk.OpenaiSdkDeepseekNamedFunctionConfig`
  - `Config.model.openai_sdk.OpenaiSdkDeepseekNamedToolChoiceConfig`: `src.qfaos.config.model.openai_sdk.OpenaiSdkDeepseekNamedToolChoiceConfig`
  - `Config.model.openai_sdk.OpenaiSdkDeepseekConfig`: `src.qfaos.config.model.openai_sdk.OpenaiSdkDeepseekConfig`
  - `Config.model.openai_sdk.DeepSeekClient`: `src.qfaos.config.model.openai_sdk.DeepSeekClient`
  - `Config.memory.Memory`: `src.qfaos.config.memory.backend.Memory`
  - `Config.observability.Jsonl`: `src.qfaos.config.observability.jsonl.Jsonl`
  - `Config.tools.Pytool`: `src.qfaos.config.tools.pytool.Pytool`
- [修饰器与注册入口](./05_修饰器与注册入口.md)
  - `qfaos_doc`: `src.domain.doc_decorators.qfaos_doc`
  - `qfaos_doc.cls`: `src.domain.doc_decorators.qfaos_doc.cls`
  - `qfaos_doc.method`: `src.domain.doc_decorators.qfaos_doc.method`
  - `qfaos_doc.function`: `src.domain.doc_decorators.qfaos_doc.function`
  - `qfaos_doc.config`: `src.domain.doc_decorators.qfaos_doc.config`
  - `qfaos_doc.decorator`: `src.domain.doc_decorators.qfaos_doc.decorator`
  - `qfaos_pytool`: `src.domain.decorators.qfaos_pytool`
  - `QFAOS.pytool`: `src.qfaos.qfaos.QFAOS.pytool`
  - `register_pytool_instance`: `src.qfaos.qfaos.QFAOS.register_pytool_instance`
  - `register_pytool`: `src.qfaos.qfaos.QFAOS.register_pytool`
