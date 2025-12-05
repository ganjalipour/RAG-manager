from langchain.prompts import PromptTemplate

from apps.chat.models import Message
from llm_toolkit import LLMFactory
from logger import LOG


class SummaryEmotionGenerator:
    def __init__(self, conversation, language="English"):
        self.conversation = conversation
        self.language = language
        self.messages = Message.objects.filter(conversation=conversation).order_by(
            "created_at"
        )

        self.llm = LLMFactory.create_model().get_model()

        self.prompt_template = PromptTemplate(
            input_variables=["chat_history", "language"],
            template=(
                "You are an assistant analyzing a full conversation between a human user and a bot.\n"
                "Summarize this conversation in one short paragraph, written in {language}, explaining what the user wanted and how the bot responded.\n"
                "Also provide your judgment on the user's emotional state at the end — were they happy, frustrated, confused, angry, etc.\n\n"
                "Format your answer like this:\n"
                "**Summary:** <your summary>\n"
                "**User Emotion:** <emotion>\n\n"
                "Conversation:\n{chat_history}\n"
            ),
        )

        self.chain = self.prompt_template | self.llm

    def build_chat_history(self):
        return "\n".join(
            f"{'Bot' if msg.is_bot else 'User'}: {msg.content}" for msg in self.messages
        )

    def generate(self):
        try:
            chat_text = self.build_chat_history()
            result = self.chain.invoke(
                {
                    "chat_history": chat_text,
                    "language": self.language,
                }
            )
            summary_text = result.content.strip()

            self.conversation.summary = summary_text
            self.conversation.save()
            return summary_text
        except Exception as e:
            LOG.error(f"[SummaryEmotionGenerator] Failed to generate summary: {str(e)}")
            return "Error generating summary."
