from fastapi import HTTPException
from openai import OpenAIError

class TranscriptionService:
    def __init__(self, gateway):
        self.gateway = gateway

    async def transcribe(self, audio, filename, mime):
        client = self.gateway.require_client()
        try:
            result = await client.audio.transcriptions.create(
                model=self.gateway.settings.openai_transcription_model,
                file=(filename, audio, mime), response_format='json',
            )
            return result.text.strip()
        except OpenAIError:
            raise HTTPException(502, 'No se pudo transcribir el audio con OpenAI. Reintentá el fragmento pendiente.') from None
