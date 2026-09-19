from fastapi import HTTPException
from openai import AsyncOpenAI, OpenAIError
from pydantic import ValidationError

class OpenAIGateway:
    def __init__(self, settings):
        self.settings = settings
        self.client = AsyncOpenAI(api_key=settings.openai_api_key, timeout=45, max_retries=1) if settings.openai_api_key else None

    def require_client(self):
        if self.client is None:
            raise HTTPException(503, 'Configurá OPENAI_API_KEY en .env y reiniciá el servidor.')
        return self.client

    async def structured(self, instructions, context, schema):
        client = self.require_client()
        try:
            response = await client.responses.parse(
                model=self.settings.openai_analysis_model,
                instructions=instructions,
                input=context, text_format=schema, store=False,
            )
            if response.output_parsed is None:
                raise ValueError('Missing structured output')
            return response.output_parsed
        except (OpenAIError, ValidationError, ValueError):
            raise HTTPException(502, 'OpenAI no pudo generar una respuesta válida. Podés reintentar; la sesión se conserva.') from None
