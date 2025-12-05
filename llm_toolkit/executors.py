# from logger import LOG
from timeout_decorator import timeout

from llm_toolkit import LLMFactory
from utils import get_conf

openai_classifier = LLMFactory.create_model().get_model(
    temperature=float(get_conf("CLASSIFICATION_TEMPERATURE")),
    model_kwargs={"top_p": float(get_conf("CLASSIFICATION_TOP_P"))},
)

CHAT_TIMEOUT = int(get_conf("CHAT_TIMEOUT", 10))


class ModelExecutors:
    @staticmethod
    @timeout(CHAT_TIMEOUT)
    def product_inquery_classification_executor(inputs) -> tuple:
        """Classifies the intent of a product inquiry and extracts relevant information.

        Args:
            inputs (dict): A dictionary containing the following keys:
                - "input" (str): The original user-provided text query.
                - "product_reference" (str, optional): Reference to the product being discussed, if applicable.
                - "classification" (object): A classification object with intent-related attributes
                  (e.g., `is_related_to_product`, `identity_query`, etc.).
                - "rephrased_text" (AIMessage): The rephrased version of the user's input for further processing.

        Returns:
            tuple: A tuple containing:
                - intent (str): The classified intent of the query (e.g., "Question", "ProductQA", "SearchProduct").
                - slots (dict): A dictionary of extracted attributes or parameters for the intent. Keys vary
                  depending on the intent (e.g., "item_no", "product").
                - rephrased_text (str): The relevant text for the intent (original or rephrased based on the case).
        """

        text = inputs["latest_input"]
        product_reference = inputs.get("product_reference")
        response = vars(inputs["classification"])

        rephrased_text = inputs["rephrased_text"].content
        # LOG.info(f"Rephrased from `{text}` to `{rephrased_text}`")

        #         LOG.info(f"Inquery Classification Response: {response}")

        intent = "Question"
        if product_reference and (
            response["is_related_to_product"] or response["item_or_product_no"]
        ):
            intent = "ProductQA"
            return intent, {}, rephrased_text

        if response["identity_query"]:
            return "PersonalInformation", {}, text

        if not response["is_related"]:
            # LOG.info("This provided text is not related to technology. Returning NAN")
            return "NAN", {}, rephrased_text

        slots = {
            "item_no": response.get("item_or_product_no", 0),
            # "product": product,
        }

        return intent, slots, rephrased_text


if __name__ == "__main__":
    input_text_ = "how can i open my table"
    response_dict = ModelExecutors.product_inquery_classification_executor(
        input_text_, "-1"
    )
    print(response_dict)
