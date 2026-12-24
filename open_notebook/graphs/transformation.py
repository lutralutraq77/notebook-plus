from typing import Any, Optional

from ai_prompter import Prompter
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.graph import END, START, StateGraph
from typing_extensions import NotRequired, TypedDict

from open_notebook.ai.provision import provision_langchain_model
from open_notebook.domain.notebook import Source
from open_notebook.domain.transformation import DefaultPrompts, Transformation
from open_notebook.exceptions import (
    IncompleteGenerationError,
    InvalidInputError,
    OpenNotebookError,
)
from open_notebook.graphs.part_notes import (
    NOTES_NOTICE,
    Document,
    room_after_refusal,
    room_for_documents,
    shorten_documents,
    without_small_fallbacks,
)
from open_notebook.utils import clean_thinking_content, token_count
from open_notebook.utils.error_classifier import classify_error, is_context_length_error
from open_notebook.utils.text_utils import extract_text_content, reached_output_limit


class TransformationState(TypedDict):
    input_text: str
    source: Source
    # The source that input_text is the full text of, when the caller saves the
    # insight itself: notes on the parts of a long text are kept with it.
    notes_source: NotRequired[Source]
    transformation: Transformation
    output: str


async def _transform(
    system_prompt: str, document: Document, model_id: Optional[str], instructions: str
) -> Any:
    """The model's response, over notes on the document if it's too long whole."""

    async def ask(text: str) -> Any:
        payload = [SystemMessage(content=system_prompt), HumanMessage(content=text)]
        prompt = system_prompt + text
        chain = await provision_langchain_model(
            prompt, model_id, "transformation", max_tokens=8192
        )
        chain = without_small_fallbacks(chain, token_count(prompt))
        return await chain.ainvoke(payload)

    async def notes(room: int) -> str:
        [short] = await shorten_documents([document], room, model_id, instructions)
        return f"{NOTES_NOTICE}\n\n{short.text}"

    text = document.text
    other_tokens = token_count(system_prompt + NOTES_NOTICE)
    room = await room_for_documents(system_prompt + text, other_tokens, model_id)
    if room is not None:
        text = await notes(room)
    try:
        return await ask(text)
    except Exception as e:
        if not is_context_length_error(e):
            raise
        room = await room_after_refusal(token_count(text), other_tokens, model_id)
        if room is None:
            raise
        return await ask(await notes(room))


async def run_transformation(state: dict, config: RunnableConfig) -> dict:
    source_obj = state.get("source")
    source: Source = source_obj if isinstance(source_obj, Source) else None  # type: ignore[assignment]
    content = state.get("input_text")
    assert source or content, "No content to transform"
    transformation: Transformation = state["transformation"]

    try:
        if not content:
            content = source.full_text
        if not content or not str(content).strip():
            # A source whose extraction produced no text would hand the model
            # an empty input, and whatever it invents would be saved as an
            # insight.
            raise InvalidInputError("There is no text content to transform")
        # transformation.prompt is user-controlled free text. Never compile it as
        # Jinja template *source* (Prompter(template_text=...)) - pass it as a
        # plain render variable into a fixed, developer-authored template instead.
        # See docs/7-DEVELOPMENT/security.md (GHSA-f35w-wx37-26q7).
        instructions = transformation.prompt
        # Notes on the parts of a long text are kept only with the text's source.
        text_of = source or state.get("notes_source")
        title = (text_of.title if text_of else None) or "Input"
        source_id = (
            str(text_of.id) if text_of and content == text_of.full_text else None
        )
        default_prompts: DefaultPrompts = await DefaultPrompts.get_instance(
            force_reload=True
        )  # type: ignore[assignment]
        if default_prompts.transformation_instructions:
            instructions = (
                f"{default_prompts.transformation_instructions}\n\n{instructions}"
            )

        from open_notebook.study.outputs import KINDS as STUDY_KINDS

        output_kind = getattr(transformation, "output_kind", None)
        if isinstance(output_kind, str) and output_kind in STUDY_KINDS:
            # Built-in study transformation: same validated pipeline as the
            # notebook Generate action; the insight gets the rendered Markdown.
            from open_notebook.study.generate import (
                SourceText,
                generate_study_output,
            )

            result = await generate_study_output(
                output_kind,
                [
                    SourceText(
                        id=str(text_of.id) if text_of else "source:input",
                        title=title,
                        text=str(content),
                        is_stored=source_id is not None,
                    )
                ],
                model_id=config.get("configurable", {}).get("model_id")
                or transformation.model_id,
                instructions=transformation.prompt,
            )
            if source:
                await source.add_insight(transformation.title, result.content)
            return {"output": result.content}

        system_prompt = Prompter(prompt_template="transformation/execute").render(
            data={**state, "instructions": instructions}
        )
        document = Document(
            title=title,
            text=str(content),
            source_id=source_id,
        )
        response = await _transform(
            system_prompt,
            document,
            config.get("configurable", {}).get("model_id"),
            instructions,
        )

        # Check before saving: a nonempty answer can still be incomplete.
        if reached_output_limit(response):
            raise IncompleteGenerationError(
                "The model reached its generation limit before completing the "
                "transformation. Try a shorter transformation or a different model."
            )

        # Clean thinking content from the response
        response_content = extract_text_content(response.content)
        cleaned_content = clean_thinking_content(response_content)

        if not cleaned_content.strip():
            raise IncompleteGenerationError(
                "The model returned no usable text for the transformation after "
                "removing thinking content. Try a shorter transformation or a "
                "different model."
            )

        if source:
            await source.add_insight(transformation.title, cleaned_content)

        return {
            "output": cleaned_content,
        }
    except OpenNotebookError:
        raise
    except Exception as e:
        error_class, user_message = classify_error(e)
        raise error_class(user_message) from e


agent_state = StateGraph(TransformationState)
agent_state.add_node("agent", run_transformation)  # type: ignore[type-var]
agent_state.add_edge(START, "agent")
agent_state.add_edge("agent", END)
graph = agent_state.compile()
