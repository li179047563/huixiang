from app.kernel.prompt_registry import render, required_variables
from app.kernel.flow_engine import Node, Workflow, validate
from app.kernel.model_gateway import route

def test_render():
    assert render("你是{{persona.name}}", {"persona": {"name": "妈妈"}}) == "你是妈妈"
    assert required_variables("{{a}}{{b}}") == {"a", "b"}

def test_workflow_validate():
    wf = Workflow(1, [Node("n1", "llm_generate", {"prompt_ref": "prompt://memorial/reply"})], [])
    assert validate(wf) == []

def test_route():
    reg = [{"model": "m1", "tags": ["expression"], "cost_per_1k": 2},
           {"model": "m2", "tags": ["expression", "cheap"], "cost_per_1k": 1}]
    assert route({"expression"}, reg)["model"] == "m2"
