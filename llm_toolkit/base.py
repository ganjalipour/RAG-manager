from abc import ABC, abstractmethod
from typing import Type

# from langchain_core.pydantic_v1 import BaseModel
from pydantic import BaseModel


class LLMBase(ABC):
    def __init__(self, class_name: Type[BaseModel] = None):
        self.class_name = class_name
        self.chain = None
        self.setup_chain()

    @abstractmethod
    def setup_chain(self):
        pass

    def process_input(self, input_data: dict):
        if self.chain:
            return self.chain.invoke(input_data)
        else:
            raise NotImplementedError(
                "Chain is not set up, make sure you set setup_chain method correctly"
            )
