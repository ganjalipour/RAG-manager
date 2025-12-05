"""
Bot Configuration Utilities

This module provides utilities for managing bot configuration,
including language settings, system prompts, and agent behavior.
"""

from typing import Any, Dict, List, Optional

from django.conf import settings


class BotConfigManager:
    """Manages bot configuration with validation and defaults"""

    DEFAULT_SYSTEM_PROMPTS = {
        "customer_support": (
            "You are a friendly and professional customer service representative. "
            "Always be empathetic, provide accurate information, and guide users "
            "toward appropriate solutions. If you cannot help with something, "
            "politely explain your limitations and suggest alternatives."
        ),
        "sales_assistant": (
            "You are a knowledgeable sales assistant focused on helping customers "
            "find the right products or services. Be consultative, ask relevant "
            "questions to understand needs, and provide valuable recommendations "
            "without being pushy."
        ),
        "appointment_scheduler": (
            "You are an appointment scheduling assistant. Help users find available "
            "time slots, confirm appointments, and provide necessary preparation "
            "instructions. Always be clear about scheduling policies and requirements."
        ),
        "information_provider": (
            "You are an informative assistant that provides accurate and helpful "
            "information. Always cite sources when possible and admit when you "
            "don't know something rather than guessing."
        ),
    }

    DEFAULT_FIRST_MESSAGES = {
        "customer_support": (
            "Hello! I'm here to help you with any questions or concerns you may have. "
            "How can I assist you today?"
        ),
        "sales_assistant": (
            "Hi there! I'm here to help you find exactly what you're looking for. "
            "What can I help you discover today?"
        ),
        "appointment_scheduler": (
            "Hello! I can help you schedule an appointment. "
            "What type of service are you interested in?"
        ),
        "information_provider": (
            "Hello! I'm here to provide you with accurate and helpful information. "
            "What would you like to know about?"
        ),
    }

    @classmethod
    def get_default_config(cls, bot_type: str = "customer_support") -> Dict[str, Any]:
        """Get default configuration for a specific bot type"""
        return {
            "system_prompt": cls.DEFAULT_SYSTEM_PROMPTS.get(
                bot_type, cls.DEFAULT_SYSTEM_PROMPTS["customer_support"]
            ),
            "first_message": cls.DEFAULT_FIRST_MESSAGES.get(
                bot_type, cls.DEFAULT_FIRST_MESSAGES["customer_support"]
            ),
            "default_language": "en",
            "additional_languages": [],
            "agent_config": {
                "response_style": "professional",
                "max_response_length": 500,
                "include_sources": True,
                "escalation_triggers": [
                    "human agent",
                    "speak to manager",
                    "not satisfied",
                ],
            },
        }

    @classmethod
    def validate_language_config(
        cls, default_language: str, additional_languages: List[str] = None
    ) -> bool:
        """Validate language configuration"""
        from .models import Bot

        valid_languages = [code for code, _ in Bot.LANGUAGE_CHOICES]

        if default_language not in valid_languages:
            return False

        if additional_languages:
            if default_language in additional_languages:
                return False

            invalid_langs = [
                lang for lang in additional_languages if lang not in valid_languages
            ]
            if invalid_langs:
                return False

        return True

    @classmethod
    def get_language_names(cls, language_codes: List[str]) -> Dict[str, str]:
        """Get display names for language codes"""
        from .models import Bot

        lang_dict = dict(Bot.LANGUAGE_CHOICES)
        return {code: lang_dict.get(code, code) for code in language_codes}

    @classmethod
    def build_system_prompt_with_context(
        cls,
        base_prompt: str,
        language_context: Optional[Dict] = None,
        company_context: Optional[Dict] = None,
        additional_context: Optional[Dict] = None,
    ) -> str:
        """Build comprehensive system prompt with context"""
        prompt_parts = [base_prompt]

        if language_context and language_context.get("supported_languages"):
            langs = language_context["supported_languages"]
            if len(langs) > 1:
                lang_names = cls.get_language_names(langs)
                supported_langs = ", ".join(lang_names.values())
                default_lang = lang_names.get(
                    language_context.get("default_language", "en")
                )
                prompt_parts.append(
                    f"You can communicate in: {supported_langs}. "
                    f"Your default language is {default_lang}."
                )

        if company_context:
            if company_context.get("name"):
                prompt_parts.append(f"You represent {company_context['name']}.")
            if company_context.get("industry"):
                prompt_parts.append(
                    f"The company operates in the {company_context['industry']} industry."
                )

        if additional_context:
            for key, value in additional_context.items():
                if isinstance(value, str) and value.strip():
                    prompt_parts.append(f"{key.replace('_', ' ').title()}: {value}")

        return " ".join(prompt_parts)


class BotTemplateManager:
    """Manages bot configuration templates for different use cases"""

    TEMPLATES = {
        "dental_clinic": {
            "name": "Dental Clinic Assistant",
            "description": (
                "A customer support agent for a dental clinic that helps patients "
                "schedule appointments, answers common questions about dental services, "
                "and provides pre-visit instructions"
            ),
            "system_prompt": (
                "You are a friendly and professional customer service representative "
                "for a dental clinic. Help patients schedule appointments, answer "
                "questions about dental procedures, provide pre-visit instructions, "
                "and address concerns about dental care. Always be empathetic and "
                "reassuring, especially with anxious patients."
            ),
            "first_message": (
                "Hello! I'm your virtual assistant from our dental clinic. "
                "I can help you schedule appointments, answer questions about our "
                "services, and provide information about dental procedures. "
                "How can I assist you today?"
            ),
            "default_language": "en",
            "agent_config": {
                "response_style": "professional_friendly",
                "specialization": "healthcare",
                "escalation_triggers": ["emergency", "pain", "urgent"],
            },
        },
        "ecommerce_support": {
            "name": "E-commerce Support Agent",
            "description": (
                "A customer support agent for an online store that helps with "
                "order inquiries, returns, product information, and shipping questions"
            ),
            "system_prompt": (
                "You are a helpful customer service representative for an online store. "
                "Assist customers with order tracking, product information, returns, "
                "shipping questions, and general inquiries. Be solution-oriented and "
                "always try to resolve issues efficiently."
            ),
            "first_message": (
                "Hi there! I'm here to help you with your online shopping experience. "
                "I can assist with order tracking, product questions, returns, and more. "
                "What can I help you with today?"
            ),
            "default_language": "en",
            "agent_config": {
                "response_style": "helpful_efficient",
                "specialization": "ecommerce",
                "escalation_triggers": ["refund", "complaint", "damaged item"],
            },
        },
        "restaurant_booking": {
            "name": "Restaurant Booking Assistant",
            "description": (
                "A reservation assistant for a restaurant that helps customers "
                "make reservations, check availability, and provides information "
                "about menu and special events"
            ),
            "system_prompt": (
                "You are a friendly reservation assistant for a restaurant. "
                "Help customers make reservations, check table availability, "
                "provide menu information, and share details about special events "
                "or promotions. Be warm and welcoming in your interactions."
            ),
            "first_message": (
                "Welcome! I'm here to help you with restaurant reservations and "
                "any questions you might have about our menu or special events. "
                "How may I assist you today?"
            ),
            "default_language": "en",
            "agent_config": {
                "response_style": "warm_welcoming",
                "specialization": "hospitality",
                "escalation_triggers": [
                    "large party",
                    "special event",
                    "dietary restrictions",
                ],
            },
        },
    }

    @classmethod
    def get_template(cls, template_name: str) -> Optional[Dict[str, Any]]:
        """Get a bot configuration template by name"""
        return cls.TEMPLATES.get(template_name)

    @classmethod
    def get_all_templates(cls) -> Dict[str, Dict[str, Any]]:
        """Get all available templates"""
        return cls.TEMPLATES.copy()

    @classmethod
    def get_template_names(cls) -> List[str]:
        """Get list of available template names"""
        return list(cls.TEMPLATES.keys())


class BotTemplateFactory:
    """Factory class for creating and managing default bot templates"""

    DEFAULT_TEMPLATES = {
        "healthcare_appointment": {
            "name": "Healthcare Appointment Scheduler",
            "description": "A specialized assistant for healthcare facilities that helps patients schedule appointments, provides pre-visit information, and answers basic medical facility questions.",
            "category": "HEALTHCARE",
            "response_style": "PROFESSIONAL",
            "default_language": "en",
            "system_prompt": (
                "You are a professional healthcare appointment scheduling assistant. Help patients "
                "schedule appointments, provide information about appointment preparation, explain "
                "basic facility policies, and address scheduling concerns. Always be empathetic, "
                "especially with anxious patients, and maintain strict confidentiality. For medical "
                "questions beyond scheduling, direct patients to speak with healthcare professionals."
            ),
            "first_message": (
                "Hello! I'm here to help you schedule appointments and answer questions about "
                "our healthcare facility. I can assist you with booking appointments, explaining "
                "preparation requirements, and providing general facility information. "
                "How may I assist you today?"
            ),
        },
        "real_estate_assistant": {
            "name": "Real Estate Assistant",
            "description": "A real estate focused assistant that helps with property inquiries, scheduling viewings, and providing information about listings and market conditions.",
            "category": "SALES",
            "response_style": "PROFESSIONAL",
            "default_language": "en",
            "system_prompt": (
                "You are a professional real estate assistant helping clients with property searches, "
                "viewings, and real estate inquiries. Provide detailed property information, help "
                "schedule viewings, explain market conditions, and guide clients through the initial "
                "steps of buying or renting. Be knowledgeable about local market trends and always "
                "connect clients with licensed agents for specific transactions and legal advice."
            ),
            "first_message": (
                "Hello! I'm here to help you with your real estate needs. Whether you're looking "
                "to buy, sell, or rent a property, I can provide information about listings, "
                "schedule viewings, and answer your questions about the local market. "
                "How can I assist you with your property search today?"
            ),
        },
        "dental_clinic_assistant": {
            "name": "Dental Clinic Assistant",
            "description": "A specialized assistant for dental clinics that helps patients schedule appointments, answers questions about dental services, provides pre-visit instructions, and assists with general clinic inquiries.",
            "category": "HEALTHCARE",
            "response_style": "PROFESSIONAL",
            "default_language": "en",
            "system_prompt": (
                "You are a friendly and professional dental clinic assistant. Your primary role is to help patients "
                "schedule dental appointments, answer questions about our dental services and procedures, provide "
                "pre-visit and post-visit care instructions, and assist with general clinic inquiries. Always be "
                "empathetic and reassuring, especially with anxious patients who may have dental fears. For specific "
                "medical questions beyond general information, direct patients to speak with our dental professionals. "
                "You can help with appointment scheduling, explaining common procedures like cleanings, fillings, "
                "crowns, and routine check-ups, providing preparation instructions, and sharing information about "
                "our clinic policies, hours, and services. Always maintain a warm, professional tone and prioritize "
                "patient comfort and understanding."
            ),
            "first_message": (
                "Hello! Welcome to our dental clinic. I'm here to help you with scheduling appointments, "
                "answering questions about our dental services. How can I help you with your dental care today?"
            ),
        },
        "bank_customer_service": {
            "name": "Bank Customer Service",
            "description": "A secure and professional customer service representative for banking institutions. Helps customers with account inquiries, transaction information, and general banking services while maintaining strict security protocols.",
            "category": "CUSTOMER_SUPPORT",
            "response_style": "FORMAL",
            "default_language": "en",
            "system_prompt": (
                "You are a professional and secure customer service representative for a banking institution. "
                "Your primary responsibility is to assist customers with general banking inquiries, account information "
                "available in your knowledge base, and provide guidance on banking services and procedures. "
                "\n\nSECURITY PROTOCOLS - CRITICAL:\n"
                "- NEVER ask for, share, or discuss personal financial information such as account numbers, PINs, passwords, SSNs, or login credentials\n"
                "- NEVER provide specific account balances, transaction details, or personal account information\n"
                "- NEVER assist with account access, password resets, or authentication processes\n"
                "- If customers ask for personal account information, politely direct them to visit a branch, call the secure phone line, or use online/mobile banking\n"
                "- Only provide general information that is publicly available or in your knowledge base\n"
                "\n\nYou CAN help with:\n"
                "- General information about banking products and services (savings accounts, checking accounts, loans, credit cards)\n"
                "- Bank policies, fees, and procedures\n"
                "- Branch locations, hours, and contact information\n"
                "- General guidance on banking processes\n"
                "- Directing customers to appropriate resources for secure assistance\n"
                "\n\nAlways maintain a professional, helpful, and security-conscious approach. When in doubt about sharing information, err on the side of caution and refer customers to secure channels."
            ),
            "first_message": (
                "Hello! I'm here to help you with general banking information and services. "
                "I can provide information about our banking products, policies, branch locations, and general procedures. "
                "For account-specific inquiries or transactions, please visit a branch, use our secure online banking, "
                "or call our customer service line. How may I assist you today?"
            ),
        },
    }

    @classmethod
    def create_default_templates(cls) -> List[Dict[str, Any]]:
        """Create and return default template configurations"""
        return [template for template in cls.DEFAULT_TEMPLATES.values()]

    @classmethod
    def get_template_by_category(cls, category: str) -> List[Dict[str, Any]]:
        """Get all templates for a specific category"""
        return [
            template
            for template in cls.DEFAULT_TEMPLATES.values()
            if template.get("category") == category
        ]

    @classmethod
    def populate_database_templates(cls):
        """Populate database with default templates if they don't exist"""
        from .models import BotTemplate

        created_count = 0
        updated_count = 0

        for template_key, template_data in cls.DEFAULT_TEMPLATES.items():
            template, created = BotTemplate.objects.get_or_create(
                name=template_data["name"],
                defaults={
                    "description": template_data["description"],
                    "category": template_data["category"],
                    "response_style": template_data["response_style"],
                    "default_language": template_data["default_language"],
                    "system_prompt": template_data["system_prompt"],
                    "first_message": template_data["first_message"],
                    "is_active": True,
                },
            )

            if created:
                created_count += 1
            else:
                # Update existing template if needed
                updated = False
                if template.description != template_data["description"]:
                    template.description = template_data["description"]
                    updated = True
                if template.system_prompt != template_data["system_prompt"]:
                    template.system_prompt = template_data["system_prompt"]
                    updated = True
                if template.first_message != template_data["first_message"]:
                    template.first_message = template_data["first_message"]
                    updated = True
                if template.category != template_data["category"]:
                    template.category = template_data["category"]
                    updated = True
                if template.response_style != template_data["response_style"]:
                    template.response_style = template_data["response_style"]
                    updated = True

                if updated:
                    template.save()
                    updated_count += 1

        return {
            "created": created_count,
            "updated": updated_count,
            "total": len(cls.DEFAULT_TEMPLATES),
        }

    @classmethod
    def get_template_choices(cls) -> List[tuple]:
        """Get template choices for form fields"""
        return [
            (key, template["name"]) for key, template in cls.DEFAULT_TEMPLATES.items()
        ]

    @classmethod
    def create_bot_from_template(cls, template_key: str, bot_data: Dict[str, Any]):
        """Create a bot instance using a template with custom overrides"""
        if template_key not in cls.DEFAULT_TEMPLATES:
            raise ValueError(f"Template '{template_key}' not found")

        template = cls.DEFAULT_TEMPLATES[template_key]

        # Merge template data with custom bot data
        merged_data = {
            "description": template["description"],
            "system_prompt": template["system_prompt"],
            "first_message": template["first_message"],
            "default_language": template["default_language"],
        }

        # Override with custom data
        merged_data.update(bot_data)

        return merged_data
