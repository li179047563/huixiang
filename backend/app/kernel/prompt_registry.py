"""提示词注册中心：五层拼装（安全/角色类型/角色实例/场景/记忆注入）。
节点只存引用 prompt://memorial/reply，运行时取模板填变量。"""
from jinja2 import Environment, StrictUndefined, meta

_env = Environment(undefined=StrictUndefined)

def required_variables(template: str) -> set[str]:
    return meta.find_undeclared_variables(_env.parse(template))

def render(template: str, variables: dict) -> str:
    missing = required_variables(template) - variables.keys()
    if missing:
        raise ValueError(f"提示词变量缺失: {sorted(missing)}")
    return _env.from_string(template).render(**variables)

def assemble(layers: list[str], variables: dict) -> str:
    """按优先级拼装各层模板，安全层在最前、不可被下层覆盖。"""
    return "\n\n".join(render(t, variables) for t in layers if t.strip())
