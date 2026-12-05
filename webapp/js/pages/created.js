// Test yaratilgandan keyingi ekran (create va import uchun umumiy).
import { copyText, esc, getMe, hideMainButton, shareLink } from '../core.js';

export async function createdScreen(view, test) {
  hideMainButton();
  const me = await getMe();
  const link = `https://t.me/${me.bot_username}?start=t_${test.code}`;
  const choiceOnly = !test.question_types.includes('o') && !test.has_text;
  view.innerHTML = `
    <div class="card p-6 text-center">
      <div class="text-5xl">🎉</div>
      <div class="mt-2 text-lg font-bold">Test yaratildi!</div>
      <div class="mt-1 text-muted">${esc(test.title)} · ${test.question_count} ta savol</div>
      <div class="mt-5 text-xs uppercase tracking-wide text-muted">Test kodi</div>
      <div class="text-5xl font-extrabold tracking-widest text-accent">${test.code}</div>
      ${choiceOnly ? `<div class="mt-3 text-sm text-muted">Botga matn bilan: <code class="text-neutral-100">${test.code}*abcd...</code></div>` : ''}
      <div class="mt-4 break-all rounded-xl bg-black p-3 text-sm text-muted">${esc(link)}</div>
    </div>
    <div class="mt-4 grid grid-cols-2 gap-3">
      <button class="btn btn-ghost" id="copy">📋 Nusxalash</button>
      <button class="btn btn-ghost" id="share">📤 Ulashish</button>
      <button class="btn btn-primary col-span-2" data-go="test/${test.id}">⚙️ Test panelini ochish</button>
    </div>`;
  view.querySelector('#copy').onclick = () => copyText(link);
  view.querySelector('#share').onclick = () => shareLink(link, `📝 ${test.title} — test kodi: ${test.code}`);
}
