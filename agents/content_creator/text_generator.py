"""
Text Generator - Module for generating text content using OpenAI's GPT models.

Handles creating prompts, calling the OpenAI API, and processing responses
for different content types and platforms.
"""

import logging
import os
import time
from typing import Dict, Any, Optional, Union

from openai import OpenAI
from openai import APIError, APITimeoutError, RateLimitError

from .brand_guidelines_manager import BrandGuidelinesManager

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("TextGenerator")

class TextGenerator:
    """
    Generates text content using OpenAI's GPT models.
    Incorporates brand guidelines and platform-specific requirements.
    """
    
    def __init__(
        self,
        brand_manager: Optional[BrandGuidelinesManager] = None,
        model: str = "gpt-4o-mini",
        temperature: float = 0.7,
        max_retries: int = 3,
        api_key: Optional[str] = None
    ):
        """
        Initialize the TextGenerator.
        
        Args:
            brand_manager: Brand guidelines manager instance
            model: OpenAI model to use
            temperature: Creativity parameter (0.0-1.0)
            max_retries: Maximum number of API call retries
        """
        self.brand_manager = brand_manager or BrandGuidelinesManager()
        self.model = model
        self.temperature = temperature
        self.max_retries = max_retries

        self.api_key = api_key or os.environ.get("OPENAI_API_KEY")
        self.client: Optional[OpenAI] = OpenAI(api_key=self.api_key) if self.api_key else None
        if not self.client:
            logger.warning("OpenAI API key not found. Text generation will fail.")
        
        logger.info("TextGenerator initialized with model: %s", model)
    
    def generate_text(
        self,
        prompt: Optional[str] = None,
        max_length: int = 1000,
        temperature: Optional[float] = None,
        context: Optional[Dict[str, Any]] = None,
        platform: Optional[str] = None
    ) -> Union[str, Dict[str, Any]]:
        """
        Generate text content using the OpenAI API.
        
        Args:
            prompt: The prompt to send to the API
            max_length: Maximum length of generated text
            temperature: Optional override for creativity parameter
            
        Returns:
            Generated text content
        """
        if not self.client:
            raise ValueError("OpenAI API key not configured")

        if context is not None and prompt is None:
            prompt = self._build_prompt_from_context(context=context, platform=platform)

        if not prompt:
            raise ValueError("Prompt is required")

        # Use instance temperature if not overridden
        temp = temperature if temperature is not None else self.temperature

        # Track retries
        retries = 0
        while retries <= self.max_retries:
            try:
                logger.info("Generating text with prompt: %s", prompt[:100] + "..." if len(prompt) > 100 else prompt)

                # Call the OpenAI API
                response = self.client.chat.completions.create(
                    model=self.model,
                    messages=[
                        {"role": "system", "content": self._get_system_message()},
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=max_length,
                    temperature=temp,
                    n=1
                )

                # Extract the generated text
                generated_text = (response.choices[0].message.content or "").strip()

                logger.info("Successfully generated text (%d characters)", len(generated_text))
                if context is not None:
                    key = "caption" if (platform or "").lower() == "instagram" else "text"
                    return {key: generated_text, "platform": (platform or "").lower()}
                return generated_text

            except RateLimitError:
                retries += 1
                wait_time = 2 ** retries  # Exponential backoff
                logger.warning("Rate limit hit. Retrying in %d seconds...", wait_time)
                time.sleep(wait_time)

            except (APIError, APITimeoutError) as e:
                retries += 1
                wait_time = 2 ** retries
                logger.warning("API error: %s. Retrying in %d seconds...", str(e), wait_time)
                time.sleep(wait_time)

            except Exception as e:
                logger.error("Error generating text: %s", str(e))
                raise

        raise Exception(f"Failed to generate text after {self.max_retries} retries")

    def _build_prompt_from_context(self, context: Dict[str, Any], platform: Optional[str]) -> str:
        """Build a plain-text prompt from structured context used by the newer agent."""
        trend = context.get("trend", {})
        trend_title = trend.get("title", "")
        trend_summary = trend.get("summary", trend.get("description", ""))
        hashtags = trend.get("hashtags", [])
        product_info = context.get("product_info", {})
        platform_guidelines = context.get("platform_guidelines", {})

        prompt_parts = [
            f"Create a {platform or context.get('platform', 'social media')} post.",
            f"Trend title: {trend_title}",
            f"Trend details: {trend_summary}",
        ]

        if hashtags:
            prompt_parts.append(f"Suggested hashtags: {', '.join(hashtags)}")
        if platform_guidelines:
            prompt_parts.append(f"Platform guidelines: {platform_guidelines}")
        if product_info:
            prompt_parts.append(f"Product info: {product_info}")

        prompt_parts.append("Keep content factual, engaging, and aligned with brand guidelines.")
        return "\n".join(prompt_parts)
    
    def _get_system_message(self) -> str:
        """
        Create a system message that includes brand guidelines.
        
        Returns:
            System message string for the OpenAI API
        """
        # Start with a base message
        system_message = (
            "You are a professional social media content creator specializing in "
            "educational and engaging content about astronomy, physics, and space technology. "
            "Your goal is to create factually accurate, informative, and engaging content "
            "that resonates with the target audience while following brand guidelines."
        )
        
        # Add brand guidelines if available
        if self.brand_manager.guidelines:
            brand_voice = self.brand_manager.get_brand_voice()
            if brand_voice:
                system_message += f"\n\nBrand Voice: {brand_voice}"
            
            brand_requirements = self.brand_manager.get_content_requirements()
            if brand_requirements:
                system_message += f"\n\nContent Requirements: {brand_requirements}"
            
            prohibited_content = self.brand_manager.get_prohibited_content()
            if prohibited_content:
                system_message += f"\n\nProhibited Content: {prohibited_content}"
        
        return system_message
    
    def generate_image_prompt(
        self,
        trend: Dict[str, Any],
        platform: str,
        brand_guidelines: Optional[Dict[str, Any]] = None
    ) -> str:
        """Generate a concise image prompt for image generation models."""
        title = trend.get("title", "Astronomy trend")
        summary = trend.get("summary", trend.get("description", ""))
        visual_style = ""
        if brand_guidelines:
            visual_style = str(brand_guidelines.get("visual_style", ""))
        if not visual_style and self.brand_manager:
            visual_style = str(self.brand_manager.get_visual_style())

        return (
            f"Create a high quality {platform} visual about: {title}. "
            f"Context: {summary}. "
            f"Visual direction: {visual_style}. "
            "Style should be clean, educational, and realistic."
        )

    def moderate_content(self, content: str) -> bool:
        """
        Use OpenAI's moderation endpoint to check content.
        
        Args:
            content: Text content to check
            
        Returns:
            True if content passes moderation, False otherwise
        """
        try:
            logger.info("Checking content moderation")
            if not self.client:
                return True

            response = self.client.moderations.create(input=content)

            # Check if the content was flagged
            result = response.results[0]
            if result.flagged:
                # Log which categories were flagged
                flagged_categories = [
                    category for category, flagged in result.categories.model_dump().items()
                    if flagged
                ]
                logger.warning("Content flagged for: %s", ", ".join(flagged_categories))
                return False

            return True

        except Exception as e:
            logger.error("Error checking content moderation: %s", str(e))
            # Default to True if moderation check fails
            return True 