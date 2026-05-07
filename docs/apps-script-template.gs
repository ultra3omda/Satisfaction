/**
 * MEDIANET — Apps Script à coller dans chaque Google Form du système Satisfaction.
 *
 * Procédure :
 *   1. Ouvrir le Google Form correspondant à un template Satisfaction.
 *   2. Cliquer sur les 3 points en haut à droite → « Script editor » (ou Tools → Script editor).
 *   3. Coller ce code, puis remplacer WEBHOOK_URL et SECRET par les valeurs
 *      affichées dans le dashboard (page Templates → bouton "Get Apps Script").
 *   4. Save (icône disquette) avec un nom de projet (ex. "Satisfaction Webhook").
 *   5. Clé pour activer le déclencheur :
 *        Triggers (icône horloge à gauche) → Add Trigger
 *        Function: onFormSubmit
 *        Event source: From form
 *        Event type: On form submit
 *        Save → autoriser les permissions Google demandées.
 *
 * Sécurité : la signature HMAC-SHA256 du payload est calculée avec SECRET et
 * envoyée dans l'en-tête X-Survey-Signature. Le backend rejette les requêtes
 * avec une signature invalide.
 */

const WEBHOOK_URL = 'https://api.your-domain.com/api/webhook/REPLACE_WITH_TEMPLATE_ID';
const SECRET      = 'REPLACE_WITH_WEBHOOK_SECRET';

function onFormSubmit(e) {
  const responses = e.response.getItemResponses();
  const payload = {
    form_id     : e.source.getId(),
    response_id : e.response.getId(),
    submitted_at: new Date().toISOString(),
    answers     : responses.map(function(r) {
      return {
        title : r.getItem().getTitle(),
        entry : r.getItem().getId().toString(),
        value : r.getResponse()
      };
    })
  };
  const body = JSON.stringify(payload);
  const sig  = Utilities.computeHmacSha256Signature(body, SECRET)
    .map(function(b) { return ((b < 0 ? b + 256 : b) | 256).toString(16).slice(1); })
    .join('');

  try {
    UrlFetchApp.fetch(WEBHOOK_URL, {
      method: 'post',
      contentType: 'application/json',
      headers: { 'X-Survey-Signature': sig },
      payload: body,
      muteHttpExceptions: true
    });
  } catch (err) {
    console.error('webhook error', err);
  }
}
