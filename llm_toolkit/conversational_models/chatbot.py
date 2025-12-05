import re
import time

from langchain_core.language_models import BaseChatModel
from weaviate.classes.query import HybridFusion

from llm_toolkit import LLMFactory
from logger import LOG
from rag_flow.answer_generator import AnswerGenerator
from rag_flow.config import EmbeddingConfig
from rag_flow.embedding_manager import EmbeddingManager, SearchMode
import pdb
import traceback

class BotConversation:
    """A class representing bot conversation functionality with RAG capabilities."""

    LANGUAGES = {"tr": "Turkish", "en": "English"}

    def __init__(
        self, chat_model: BaseChatModel, bot_id: str, history: list, language: str
    ):
        """Initializes the BotConversation instance."""
        # TODO: chat_model parameter kept for backward compatibility but not used
        self.history = history
        self.language = self.LANGUAGES.get(language, "Turkish")
        self.bot_id = bot_id

        # Create reusable AnswerGenerator instance
        answer_llm = chat_model
        self.answer_generator = AnswerGenerator(answer_llm)

    @classmethod
    def filter_text(cls, text: str) -> str:
        """Filters, processes, and cuts the given text to remove irrelevant information,
        adjust phrases, and trim the string at the last punctuation mark or special condition.

        Args:
            text (str): The text to be filtered and processed.

        Returns:
           A filtered, processed, and trimmed version of the input text.
        """
        if not text or not text.strip():
            return text

        # Store original URLs before processing
        url_pattern = r"https?://[^\s\])]+"
        urls = re.findall(url_pattern, text)
        url_map = {f"URL_PLACEHOLDER_{i}": url for i, url in enumerate(urls)}

        # Clean and adjust text
        cleaned_text = text.strip().translate(str.maketrans("", "", "#*"))
        cleaned_text = cleaned_text.replace("\n", " ").replace("  ", " ")

        # Protect URLs to prevent truncation by replacing with numbered placeholders
        for i, url in enumerate(urls):
            cleaned_text = cleaned_text.replace(url, f"URL_PLACEHOLDER_{i}")

        # Remove patterns and numbers at the end
        cleaned_text = re.sub(r"\s+-\s+[\w\s]+$", "", cleaned_text)
        if not re.search(r"(\d{4})[.!?]?$", cleaned_text):
            cleaned_text = re.sub(r"\s+\d+$", "", cleaned_text)

        # Capture first complete sentence, ignoring trailing phrases
        sentence = re.search(r"^(.*?[.!?])\s*\(", cleaned_text)
        result = sentence.group(1) if sentence else cleaned_text

        # Restore original URLs
        for placeholder, original_url in url_map.items():
            result = result.replace(placeholder, original_url)

        return result

    def _rephrase_query_with_history(self, question: str, chat_history: str) -> str:
        """Rephrases the user query into a standalone question using conversation history.

        Args:
            question (str): The current user question.

        Returns:
            str: The rephrased standalone question.
        """
        # LOG.debug(f"{self.history=}")
        # if not self.history:
        #     return question

        # Build conversation history string

        rephrasing_prompt = f"""
        You are an assistant that rephrases user queries into complete standalone questions
        by User's Latest Question and using the given conversation history for missing context.

        Conversation History:
        \"\"\"{chat_history}\"\"\"

        User's Latest Question:
        \"{question}\"

        --- Rephrasing Rules ---
        Do NOT rephrase greetings or simple salutations 
        (e.g., hi, hello, hey, hola, salut, merhaba, salam, سلام, درود).
        Return them exactly as they are.

        Only rephrase when needed. Do NOT change meaning.

        Rephrase IF:
        1. The question contains pronouns (it, this, that, they, there, one, etc.) → replace with the specific entity from history.
        2. The response is "yes" / "no" to a previous offer → expand to a full sentence with the context of the offer.
        3. The question refers to a location with "there" → clarify with the actual place mentioned in history.
        4. The question is a follow-up → include the procedure/topic from history.
        5. The question uses relative terms like "the first one", "the second one" → replace with the exact option from history.
        6. The question asks for clarification ("what times?", "how much?", "tell me more") → expand with context.
        7. The request is vague like "do that", "please send it" → clarify the action using history.

        If the question already has enough context on its own, return it exactly as is.

        --- Examples ---
        History: "We provide zirconium dental treatment"
        Q: "How much does it cost?"
        A: "How much does zirconium dental treatment cost?"

        History: "Would you like me to schedule an appointment?"
        Q: "Yes"
        A: "Yes, I would like you to schedule an appointment for me."

        History: "Our clinic is in downtown."
        Q: "Can I come there tomorrow?"
        A: "Can I come to your clinic in downtown tomorrow?"

        History: "Merhaba"
        Q: "Merhaba"
        A: "Merhaba"

        --- Response ---
        Provide only the final rephrased standalone question, nothing else.
        """

        try:
            rephrase_llm = LLMFactory.create_model().get_model(
                temperature=0.1, max_tokens=200
            )
            rephrased_question = rephrase_llm.invoke(rephrasing_prompt).content.strip()
            LOG.debug(f"Rephrased query: '{question}' -> '{rephrased_question}'")
            return rephrased_question
        except Exception as e:
            LOG.warning(f"Failed to rephrase query with history: {e}")
            return question

    def get_answer(self, question) -> str:
        """Generates a response based on the given input text and conversation history.

        Args:
            question (str): The input received from the user.

        Returns:
            tuple: The response generated by the chat model and the 
            conversation memory.
        """
        tic = time.time()
        print("11111111")
        # pdb.set_trace()

        # Rephrase the query using conversation history to maintain context
        chat_history = ""
        for message in reversed(self.history[-3:]):
            chat_history += f"User: {message['user']}\n"
            chat_history += f"Assistant: {message['assistant']}\n"
        standalone_question = self._rephrase_query_with_history(question, chat_history)
        print("2222222")

        # Get bot context for intelligent fallback responses
        bot_context = None
        try:
            from apps.bots.models import Bot

            bot = Bot.objects.get(id=self.bot_id)
            bot_context = {
                "name": bot.name,
                "description": bot.description,
                "system_prompt": bot.system_prompt,
                "first_message": bot.first_message,
                "company_name": bot.company_name,
                "default_language": bot.default_language,
            }
        except Exception as e:
            LOG.warning(f"Could not fetch bot context for bot_id {self.bot_id}: {e}")

        embedding_config = EmbeddingConfig.load_from_env()
        embedding_config.collection_name = f"Bot_{self.bot_id}"
        print("33333333")
        print(self.bot_id)
        try:
            answer = EmbeddingManager(config=embedding_config).search_and_generate_answer(
                query=f"{standalone_question}",
                chat_history=chat_history,
                search_mode=SearchMode.VECTOR,
                k=6,
                next_k=0,
                previous_k=0,
                bot_context=bot_context,
                answer_generator=self.answer_generator,
                alpha=0.7,
                fusion_type=HybridFusion.RELATIVE_SCORE,
                max_vector_distance=0.8,
                query_properties=["chunk"],
            )["answer"]
            LOG.debug(f"Answer before filtering: {answer}")
            answer = self.filter_text(answer)
            LOG.debug(f"Answer after filtering: {answer}")

            LOG.debug(f"chatbot get_answer took {time.time() - tic} sec")
            return answer
        except Exception as e:
            LOG.error(f"Error generating answer 77777: {e}")
            traceback.print_exc()
            return "I'm sorry, I'm having trouble generating a response right now."
