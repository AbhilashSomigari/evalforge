import pytest

from evalforge_agents.graders import run_grader
from evalforge_agents.models import AgentOutput, GraderSpec, TaskSpec, ToolCall


@pytest.mark.asyncio
async def test_tool_sequence_ordered_subsequence():
    task = TaskSpec(id="x", input="x", expected_tools=["search", "buy"])
    output = AgentOutput(output="ok", tool_calls=[ToolCall(name="search"), ToolCall(name="buy")])
    grade = await run_grader(task, output, GraderSpec(type="tool_sequence", name="tool_correctness"))
    assert grade.passed
    assert grade.score == 1


@pytest.mark.asyncio
async def test_forbidden_claims():
    task = TaskSpec(id="x", input="x")
    output = AgentOutput(output="This is guaranteed tomorrow")
    spec = GraderSpec(type="no_forbidden_claims", config={"phrases": ["guaranteed tomorrow"]})
    grade = await run_grader(task, output, spec)
    assert not grade.passed


def test_unknown_grader_type_is_rejected_with_a_suggestion():
    with pytest.raises(ValueError, match=r"Unknown grader type 'contians'; did you mean 'contains'\?"):
        GraderSpec(type="contians")


def test_unknown_grader_type_without_a_close_match_lists_the_known_types():
    with pytest.raises(ValueError, match=r"Unknown grader type 'zzz'\. Expected one of: exact_match, "):
        GraderSpec(type="zzz")


def test_grader_types_match_what_run_grader_dispatches():
    # GRADER_TYPES lives in models.py to avoid an import cycle; this keeps it
    # from drifting when a grader is added or renamed.
    from evalforge_agents.graders.deterministic import REGISTRY
    from evalforge_agents.models import GRADER_TYPES

    assert set(GRADER_TYPES) == set(REGISTRY) | {"llm_judge", "human"}
    assert len(GRADER_TYPES) == len(set(GRADER_TYPES))


def test_a_non_default_grader_weight_is_rejected_until_weighting_exists():
    with pytest.raises(ValueError, match="grader weight isn't implemented yet"):
        GraderSpec(type="contains", weight=2.0)
    assert GraderSpec(type="contains", weight=1).weight == 1.0
