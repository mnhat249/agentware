"""Scholar metadata layer: what free paper APIs say about an arXiv paper.

Every call goes through ``tools/http.py`` (timeout, retry, kill switch, trace). Text coming
back from an API is untrusted data: it is clamped and URL-checked here, never followed.
Import the pieces from their modules (``scholar.service``, ``scholar.models``): this
package file stays empty so the store can import the models without a cycle.
"""
