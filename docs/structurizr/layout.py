# Layout data for the c4 plugin. Only data lives here; the plugin's scripts/layout.py runs it:
#   python <plugin>/scripts/layout.py <this folder>
#
# Helpers the engine gives this file (numbers from the plugin's reference/house.json):
#   positions:  (column, row) or (column, row, dy). Column and row start at 0.
#   PERSON_DY:  dy for a person with a horizontal line to a box in the same row (rule 4).
#   cx(c), cy(r): centre of a box in column c, row r. pcy(r): centre of a person in row r, not shifted.
#   gx(c), gy(r): middle of the gap left of column c, above row r. A detour runs there.
# Elements use dsl ids: "user", "shop.api". A unique tail of a long id is enough: "apiInst".
# A line is keyed (source, target); when two lines join the same pair, key each one
# (source, target, description). In a dynamic view a line may be keyed by its step number: 4.
# A label position is a percent of the visible line, from the source box edge to the target box edge.
# A deployment node that holds other elements needs no position: Lite draws it around them.
# Dimensions None: the engine picks the smallest canvas the review accepts.
# Options, an optional fifth part: {'shift': (dx, dy)} moves the whole view, for boundaries that
# would touch the canvas edge (two nested deployment nodes in column 0 or row 0).

PROJECT = 'securerag'                          # short project name, lower-case letters and digits. init.py sets it.

# Every view is for a 16:9 monitor: profile screen (house.json), at most 5 columns and 3 rows, flow left to right.
# Every view starts in column 0 and row 0. An empty first column shows as a picture pushed to the right.

DOWN = gy(2) - 60    # the split of a fork below row 1, nearer to its box: the straight branch has room for a label

LAYOUTS = {
    # view key: (positions, vertices per line, label position per line (0-100), dimensions[, options])
    'Context': (
        # The MCP client from the left and the maintainer from the right come together at the top of the system.
        {'mcpclient': (1, 0), 'maintainer': (3, 0, PERSON_DY),
         'employee': (0, 1, PERSON_DY), 'rag': (2, 1), 'docs': (3, 1)},
        {('employee', 'mcpclient'): [(cx(0), cy(0))],
         ('mcpclient', 'rag'): [(cx(2), cy(0))],
         ('maintainer', 'rag'): [(cx(2), cy(0))]},
        {('employee', 'mcpclient'): 60, ('mcpclient', 'rag'): 25, ('maintainer', 'rag'): 25},
        None,
    ),
    'Containers': (
        # The Answer Engine is the centre. Six lines, four sides: top the web chat, left the MCP server, right a fork
        # (index up, fund documents down), bottom a fork (model server, trace log).
        {'employee': (0, 0, PERSON_DY), 'mcpclient': (0, 1),
         'rag.webchat': (1, 0), 'rag.idp': (2, 0), 'rag.index': (3, 0),
         'rag.mcp': (1, 1), 'rag.core': (2, 1), 'rag.ingest': (3, 1),
         'rag.trace': (1, 2), 'rag.model': (2, 2),
         'maintainer': (4, 1, PERSON_DY), 'docs': (4, 2)},
        {('rag.webchat', 'rag.core'): [(cx(1), gy(1)), (cx(2), gy(1))],
         ('rag.core', 'rag.index'): [(gx(3), cy(1)), (gx(3), cy(0))],
         ('rag.core', 'docs'): [(gx(3), cy(1)), (gx(3), cy(2)), (cx(3), cy(2))],
         ('rag.ingest', 'docs'): [(cx(3), cy(2))],
         ('rag.core', 'rag.model'): [(cx(2), DOWN)],
         ('rag.core', 'rag.trace'): [(cx(2), DOWN), (cx(1), DOWN)]},
        {('employee', 'rag.webchat'): 40, ('mcpclient', 'rag.mcp'): 40, ('maintainer', 'rag.ingest'): 40,
         ('rag.core', 'rag.index'): 45, ('rag.core', 'docs'): 40, ('rag.ingest', 'docs'): 26,
         ('rag.core', 'rag.model'): 71, ('rag.core', 'rag.trace'): 55},
        None,
    ),
    'Components-Core': (
        # The agent (column 1) and the answer pipeline (column 3) are a mirror: both reach the search above, the exit
        # gate between them and the model client below.
        {'rag.core.ledger': (0, 0), 'rag.core.rights': (1, 0), 'rag.core.search': (2, 0), 'rag.index': (4, 0),
         'rag.core.api': (0, 1), 'rag.core.agent': (1, 1), 'rag.core.gate': (2, 1), 'rag.core.answer': (3, 1),
         'rag.mcp': (4, 1),
         'rag.core.mail': (0, 2), 'rag.core.client': (2, 2), 'rag.model': (4, 2)},
        {('rag.core.agent', 'rag.core.search'): [(cx(1), gy(1)), (cx(2), gy(1))],
         ('rag.core.answer', 'rag.core.search'): [(cx(3), gy(1)), (cx(2), gy(1))],
         ('rag.core.agent', 'rag.core.ledger'): [(cx(1), gy(1)), (cx(0), gy(1))],
         ('rag.core.agent', 'rag.core.client'): [(cx(1), gy(2)), (cx(2), gy(2))],
         ('rag.core.answer', 'rag.core.client'): [(cx(3), gy(2)), (cx(2), gy(2))],
         ('rag.core.agent', 'rag.core.mail'): [(cx(1), gy(2)), (cx(0), gy(2))]},
        {('rag.mcp', 'rag.core.answer'): 40},
        None,
        {'shift': (50, 50)},   # two boundaries (the system, the engine) in column 0 and row 0
    ),
    'Ask': (
        # Steps, left to right: 1 employee, 2 sign in, 3 engine, 4 index, 5 ledger, 6 model, 7 trace log.
        {'employee': (0, 1, PERSON_DY), 'rag.webchat': (1, 1), 'rag.idp': (1, 0),
         'rag.core': (2, 1), 'rag.index': (2, 0), 'rag.trace': (2, 2), 'rag.model': (3, 2), 'docs': (4, 1)},
        {5: [(gx(3), cy(1))], 6: [(gx(3), cy(1)), (gx(3), cy(2))]},
        {1: 40, 5: 50, 6: 50},
        None,
    ),
    'FilteredSearch': (
        # Two columns and high, not wide: this picture also goes into a post, and a phone shows it small.
        # Top to bottom: 1 the question, 2 the rights at the right, 3 the index.
        {'rag.core.answer': (0, 0), 'rag.core.search': (0, 1), 'rag.core.rights': (1, 1), 'rag.index': (0, 2)},
        {},
        {3: 80},
        None,
        {'profile': 'page', 'shift': (50, 50)},   # two boundaries (the system, the engine) in column 0 and row 0
    ),
    'Ingest': (
        # A pass starts in two ways, both are step 1: the maintainer from the left, the Answer Engine from below.
        {'docs': (1, 0), 'maintainer': (0, 1, PERSON_DY), 'rag.ingest': (1, 1), 'rag.index': (2, 1), 'rag.core': (1, 2)},
        {},
        {('maintainer', 'rag.ingest'): 40, 2: 66},
        None,
    ),
    'Measure': (
        {'maintainer': (0, 1, PERSON_DY), 'rag.golden': (1, 0), 'rag.measure': (1, 1), 'rag.replies': (1, 2),
         'rag.core': (2, 1), 'rag.index': (3, 1), 'rag.model': (2, 2)},
        {},
        {1: 40},
        None,
    ),
    'Local': (
        # One column per node. A free column between the nodes: a label must stay clear of their edges.
        {'idpInst': (0, 0), 'webchatInst': (0, 1), 'modelInst': (0, 2),
         'mcpInst': (2, 0), 'coreInst': (2, 1), 'ingestInst': (2, 2),
         'traceInst': (4, 0), 'indexInst': (4, 2)},
        {('coreInst', 'modelInst'): [(cx(2), gy(2)), (cx(1), gy(2)), (cx(1), cy(2))],
         ('coreInst', 'traceInst'): [(cx(3), cy(1)), (cx(3), cy(0))],
         ('coreInst', 'indexInst'): [(cx(3), cy(1)), (cx(3), cy(2))],
         ('ingestInst', 'indexInst'): [(cx(3), cy(2))]},
        {('ingestInst', 'indexInst'): 25, ('coreInst', 'modelInst'): 40},
        None,
        {'shift': (50, 50)},   # two nested nodes in column 0 and row 0
    ),
}
