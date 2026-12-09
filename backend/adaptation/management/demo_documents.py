"""Builds small but real Word documents (.docx) for demo course versions.

A .docx file is a zip of WordprocessingML parts; only the parts Word and
browser renderers need are written, so no third-party library is required.
"""

import io
import zipfile
from xml.sax.saxutils import escape

XML_DECLARATION = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
OPENXML = "http://schemas.openxmlformats.org"
W_NS = f"{OPENXML}/wordprocessingml/2006/main"
WORD_ML = "application/vnd.openxmlformats-officedocument.wordprocessingml"
OFFICE_RELATIONSHIPS = f"{OPENXML}/officeDocument/2006/relationships"

CONTENT_TYPES = (
    f'{XML_DECLARATION}<Types xmlns="{OPENXML}/package/2006/content-types">'
    '<Default Extension="rels" '
    'ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
    '<Default Extension="xml" ContentType="application/xml"/>'
    f'<Override PartName="/word/document.xml" ContentType="{WORD_ML}.document.main+xml"/>'
    f'<Override PartName="/word/styles.xml" ContentType="{WORD_ML}.styles+xml"/>'
    "</Types>"
)


def _relationships(rel_type: str, target: str) -> str:
    return (
        f'{XML_DECLARATION}<Relationships xmlns="{OPENXML}/package/2006/relationships">'
        f'<Relationship Id="rId1" Type="{OFFICE_RELATIONSHIPS}/{rel_type}" Target="{target}"/>'
        "</Relationships>"
    )


PACKAGE_RELS = _relationships("officeDocument", "word/document.xml")
DOCUMENT_RELS = _relationships("styles", "styles.xml")


def _style(style_id: str, name: str, size_half_points: int, *, bold: bool = False,
           color: str = "111827", space_before: int = 120) -> str:
    bold_xml = "<w:b/>" if bold else ""
    return (
        f'<w:style w:type="paragraph" w:styleId="{style_id}"><w:name w:val="{name}"/>'
        f'<w:pPr><w:spacing w:before="{space_before}" w:after="80"/></w:pPr>'
        f'<w:rPr>{bold_xml}<w:color w:val="{color}"/><w:sz w:val="{size_half_points}"/></w:rPr>'
        "</w:style>"
    )


STYLES = (
    f'{XML_DECLARATION}<w:styles xmlns:w="{W_NS}">'
    '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/>'
    '<w:sz w:val="22"/></w:rPr></w:rPrDefault></w:docDefaults>'
    + _style("Normal", "Normal", 22, space_before=0)
    + _style("Title", "Title", 40, bold=True, color="1D4ED8", space_before=0)
    + _style("Subtitle", "Subtitle", 24, color="6B7280", space_before=0)
    + _style("Heading1", "heading 1", 30, bold=True, space_before=240)
    + _style("Heading2", "heading 2", 24, bold=True, space_before=160)
    + _style("Highlight", "Highlight", 22, bold=True, color="B45309")
    + "</w:styles>"
)

COURSE_MODULES = {
    "PY101": [
        ("Python Basics", ["Variables and data types", "Input and output", "Operators"]),
        ("Control Flow", ["Conditionals", "Loops", "Pattern problems"]),
        ("Functions", ["Parameters and return values", "Scope", "Recursion"]),
        ("Collections", ["Lists and tuples", "Dictionaries and sets", "Comprehensions"]),
    ],
    "DSA201": [
        ("Arrays", ["Two pointers", "Sliding window", "Prefix sums"]),
        ("Trees", ["Binary trees", "BST operations", "Traversals"]),
        ("Graphs", ["BFS and DFS", "Shortest paths", "Topological sort"]),
        ("Dynamic Programming", ["Memoisation", "Tabulation", "Classic DP problems"]),
    ],
    "WEB301": [
        ("HTML & CSS", ["Semantic HTML", "Flexbox and grid", "Responsive layouts"]),
        ("JavaScript", ["DOM manipulation", "Async and fetch", "Modules"]),
        ("React", ["Components and props", "State and hooks", "Routing"]),
        ("Backend APIs", ["REST design", "Authentication", "Databases"]),
    ],
    "DB201": [
        ("Relational Model", ["Tables and keys", "Normalisation", "ER diagrams"]),
        ("SQL", ["Joins", "Aggregations", "Subqueries"]),
        ("Transactions", ["ACID", "Isolation levels", "Locking"]),
        ("Indexing", ["B-trees", "Query plans", "Index design"]),
    ],
}

DEFAULT_MODULES = [("Overview", ["Introduction", "Core concepts", "Practice"])]


def _paragraph(text: str, style: str = "Normal") -> str:
    return (
        f'<w:p><w:pPr><w:pStyle w:val="{style}"/></w:pPr>'
        f'<w:r><w:t xml:space="preserve">{escape(text)}</w:t></w:r></w:p>'
    )


def build_course_document(*, course_code: str, course_title: str, version_name: str,
                          audience: str, changes: list[str], extra_modules=()) -> bytes:
    """A course outline: title, what changed, modules with topics, and assessment."""
    body = [
        _paragraph(f"{course_code} · {course_title}", "Title"),
        _paragraph(f"{audience} · {version_name}", "Subtitle"),
    ]
    if changes:
        body.append(_paragraph("Changes in this version", "Heading1"))
        body.extend(_paragraph(f"• {change}", "Highlight") for change in changes)
    body.append(_paragraph("Modules", "Heading1"))
    modules = [*COURSE_MODULES.get(course_code, DEFAULT_MODULES), *extra_modules]
    for number, (module, topics) in enumerate(modules, start=1):
        body.append(_paragraph(f"Module {number}: {module}", "Heading2"))
        body.extend(_paragraph(f"• {topic}") for topic in topics)
    body.append(_paragraph("Assessment", "Heading1"))
    body.append(_paragraph("Weekly coding assignments (40%), mid-term project (20%), "
                           "final exam (40%)."))
    document = (
        f'{XML_DECLARATION}<w:document xmlns:w="{W_NS}">'
        f"<w:body>{''.join(body)}</w:body></w:document>"
    )
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr("[Content_Types].xml", CONTENT_TYPES)
        archive.writestr("_rels/.rels", PACKAGE_RELS)
        archive.writestr("word/_rels/document.xml.rels", DOCUMENT_RELS)
        archive.writestr("word/document.xml", document)
        archive.writestr("word/styles.xml", STYLES)
    return buffer.getvalue()
