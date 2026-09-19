'use strict';
window.CommandCorrections = {
  suggest(text) {
    const value = text.trim().replace(/^agente\s*[,.:!?]*\s*/i, '').replace(/[?.!]+$/, '').trim();
    // Suggest only supported actions whose topic is explicitly present.
    const trueFalse = value.match(/^(?:gen[eé]r[aá](?:me)?|crea|créame)\s+(?:(?:un|una)\s+)?(?:(?:evento|quiz|actividad)\s+(?:de\s+)?)?(?:falso\s+(?:y\s+|o\s+)?verdadero|verdadero\s+(?:y\s+|o\s+)?falso)\s*[,;:]?\s+(?:utilizando|usando|mostrando|con|sobre|de)\s+(.+)$/i);
    if (trueFalse) return `Genera un quiz de verdadero o falso sobre ${trueFalse[1].trim()}`;
    const diagram = value.match(/^(?:genera|generame|genérame|crea|creame|créame)\s+.*?diagrama(?:\s+de\s+clases)?\s+(?:de|sobre)\s+(.+)$/i);
    if (diagram) {
      const topic = diagram[1].replace(/^(?:un\s+)?ejemplo\s+de\s+/i, '').trim();
      if (topic) return `Genera un diagrama de clases de ${topic}`;
    }
    const summary = value.match(/^(?:haz|hazme|haceme|hacer|crea|créame)\s+(?:un\s+)?resumen\s+(?:de|sobre)\s+(.+)$/i);
    if (summary) return `Generame un resumen de ${summary[1].trim()}`;
    const quiz = value.match(/^(?:haz|hazme|haceme|hacer|crea|créame)\s+(?:un\s+)?quiz\s+(?:de|sobre)\s+(.+)$/i);
    if (quiz) return `Genera un quiz de ${quiz[1].trim()}`;
    return null;
  }
};
