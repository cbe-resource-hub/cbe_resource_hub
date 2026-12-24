"""
settings/packages.py
────────────────────
Configuration for third-party packages:
  TinyMCE · django-dbbackup · NH3

Adding a new package? Drop its config block here (or create a dedicated
sub-module and star-import it at the bottom of this file).
"""

# ── TinyMCE ────────────────────────────────────────────────────────────────────
TINYMCE_DEFAULT_CONFIG = {
    "theme": "silver",
    "height": 800,
    "width": "100%",
    "min_width": 800,
    "menubar": "file edit view insert format tools table help",
    "plugins": (
        "accordion autosave autoresize advlist autolink lists link image charmap "
        "preview anchor searchreplace visualblocks fullscreen insertdatetime media "
        "table code help wordcount save"
    ),
    "toolbar": (
        "undo redo | bold italic underline strikethrough | fontselect fontsizeselect "
        "formatselect | alignleft aligncenter alignright alignjustify | outdent indent | "
        "numlist bullist | forecolor backcolor removeformat | pagebreak | charmap | "
        "fullscreen preview save | insertfile image media link | code"
    ),
    "content_style": """
    body {
        font-family: Inter, sans-serif;
        font-size: 14px;
        padding: 1rem;
    }
    p,
    span,
    div,
    h1,
    h2,
    h3,
    h4,
    h5,
    h6 {
        color: var(--text-primary) !important;
    }
    
    """,
    "custom_undo_redo_levels": 10,
}
TINYMCE_COMPRESSOR: bool = False
TAGGIT_CASE_INSENSITIVE: bool = True

# ── django-dbbackup ────────────────────────────────────────────────────────────
# DBBACKUP_DATABASES lists every Django DB alias that should be backed up.
# Add or remove aliases here to control which databases are included.
# The companion tasks.py and management commands respect this list automatically.
DBBACKUP_CLEANUP_KEEP = 186
DBBACKUP_CLEANUP_KEEP_MEDIA = 0

# Each alias that appears in DATABASES must also have a connector declared here
# if a non-default connector is needed.  PostgreSQL is used for every DB.
DBBACKUP_CONNECTORS = {
    "default": {"CONNECTOR": "dbbackup.db.postgresql.PgDumpConnector"},
}

# Controls which database aliases are backed up.
# Mirror this list with whatever aliases are declared in DATABASES.
DBBACKUP_DATABASES = [
    "default",
]

DBBACKUP_FILENAME_TEMPLATE = "{databasename}-{datetime}.{extension}"
DBBACKUP_DATE_FORMAT = "%Y-%m-%d_%H-%M-%S"


# ── django-nh3 settings ──────────────────────────────────────────────────
NH3_ALLOWED_TAGS = {
    "a",
    "abbr",
    "acronym",
    "address",
    "area",
    "article",
    "aside",
    "b",
    "bdi",
    "bdo",
    "big",
    "blockquote",
    "br",
    "caption",
    "center",
    "cite",
    "code",
    "col",
    "colgroup",
    "data",
    "dd",
    "del",
    "details",
    "dfn",
    "div",
    "dl",
    "dt",
    "em",
    "figcaption",
    "figure",
    "footer",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "header",
    "hgroup",
    "hr",
    "i",
    "img",
    "ins",
    "kbd",
    "li",
    "map",
    "mark",
    "nav",
    "ol",
    "p",
    "pre",
    "q",
    "rp",
    "rt",
    "ruby",
    "s",
    "samp",
    "section",
    "small",
    "span",
    "strike",
    "strong",
    "sub",
    "summary",
    "sup",
    "table",
    "tbody",
    "td",
    "tfoot",
    "th",
    "thead",
    "time",
    "tr",
    "tt",
    "u",
    "ul",
    "var",
    "wbr",
}

NH3_ALLOWED_ATTRIBUTES = {
    "*": {"class", "title", "dir", "lang"},
    "a": {"href", "name", "target"},
    "img": {"src", "alt", "width", "height"},
    "table": {"border", "cellpadding", "cellspacing", "summary"},
    "th": {"scope", "colspan", "rowspan"},
    "td": {"colspan", "rowspan"},
}

NH3_CLEAN_CONTENT_TAGS = {"script", "style"}
NH3_LINK_REL = "noopener noreferrer nofollow"
NH3_STRIP_COMMENTS = True

NH3_ALLOWED_URL_SCHEMES = {"http", "https", "mailto", "tel"}
