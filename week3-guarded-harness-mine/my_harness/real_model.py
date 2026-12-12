"""真实模型：DeepSeek（OpenAI 兼容接口）。Key 只从环境变量读，不写进代码，不打印。"""
import os


def real_model():
    key = os.environ.get("DEEPSEEK_API_KEY")
    if not key:
        raise RuntimeError("DEEPSEEK_API_KEY 未设置：真实模型不可用。")
    from smolagents import OpenAIModel
    model_id = os.environ.get("HARNESS_MODEL_ID", "deepseek-v4-flash")
    return OpenAIModel(model_id=model_id,
                       api_base=os.environ.get("HARNESS_BASE_URL", "https://api.deepseek.com"),
                       api_key=key)
