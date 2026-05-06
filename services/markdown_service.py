import markdown


def render_markdown(md: str) -> str:
    return markdown.markdown(
        md or "",
        extensions=[
            "extra",
            "sane_lists",
            "toc",
        ],
        output_format="html5",
    )
