"""Snapshot invented HTML for Node tests using the repository's HTML parser."""
import json
import sys

from bs4 import BeautifulSoup, Tag
import soupsieve

html, selectors = json.load(sys.stdin)
root = BeautifulSoup("<body>" + html + "</body>", "html.parser").body

def snapshot(node):
    if not isinstance(node, Tag):
        return str(node)
    return dict(tag=node.name, attrs=node.attrs,
                matches=[s for s in selectors if soupsieve.match(s, node)],
                children=[snapshot(child) for child in node.children])

print(json.dumps(snapshot(root)))
