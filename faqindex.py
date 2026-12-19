"""The FAQ matcher's embedder -- all that is left of the vector index.

The reviewed FAQ (faqmatch.py) decides whether a question has an approved
answer by comparing the question's embedding with the FAQ questions' cached
vectors. That needs ONE embedding per question and nothing else: no index of
the manual, no search. The retrieval version got the vector from
retrieve.Index.query_vector; this object has the same three attributes
faqmatch and app.faq_match read (`cfg`, `model`, `query_vector`) and loads the
Gemini embedder lazily, so a page that never reaches the FAQ match costs
nothing.

The manual is not embedded anywhere in this project.
"""
import embed
import faqmatch


class FaqIndex:
    def __init__(self, model_name=faqmatch.MODEL):
        self.cfg = {"model": model_name}
        self._model = None

    @property
    def model(self):
        if self._model is None:
            self._model = embed.load_model(self.cfg["model"])
        return self._model

    def query_vector(self, query):
        """The question as the FAQ vectors were embedded (the same query
        text and task type retrieval used), or None when there is nothing to
        embed: no call, no quota (BUG-29)."""
        qt = embed.query_text(embed.expand_banglish(query))
        if not qt.strip():
            return None
        return embed._encode(self.model, [qt], "query")[0]
