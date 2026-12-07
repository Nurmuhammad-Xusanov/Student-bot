// Test yaratilgandan keyingi ekran (create va import uchun umumiy).
import { esc, getMe, hideMainButton, shareLink } from '../core.js';
import { icon } from '../ui.js';

const groupCode = (c) => String(c).replace(/^(\d{3})(\d{3})$/, '$1 $2');

export async function createdScreen(view, test) {
  hideMainButton();
  const me = await getMe();
  const link = `https://t.me/${me.bot_username}?start=t_${test.code}`;
  const choiceOnly = !test.question_types.includes('o') && !test.has_text;
  view.innerHTML = `
    <div class="card px-5 pb-6 pt-8 text-center">
      <div class="pop mx-auto mb-4 grid h-14 w-14 place-items-center rounded-full bg-emerald-500/15 text-emerald-500">${icon('check', 30)}</div>
      <div class="text-xl font-extrabold tracking-tight">Test yaratildi!</div>
      <div class="mt-1 text-sm text-muted">${esc(test.title)} · ${test.question_count} ta savol</div>
      <div class="mt-6 text-[11px] font-bold uppercase tracking-wider text-muted">Test kodi</div>
      <div class="code-block mt-2 text-[2.6rem]">${groupCode(test.code)}</div>
      ${choiceOnly ? `<div class="mt-3 text-xs text-muted">Botga matn bilan: <code class="mono rounded-md bg-fg/10 px-1.5 py-0.5 text-fg">${test.code}*abcd...</code></div>` : ''}
      <div class="mono mt-4 break-all rounded-2xl bg-fg/[.05] p-3 text-xs text-muted">${esc(link)}</div>
    </div>
    <div class="mt-3 grid grid-cols-2 gap-3">
      <button class="btn btn-ghost" data-copy="${esc(link)}">${icon('copy', 18)}<span>Nusxalash</span></button>
      <button class="btn btn-ghost" id="share">${icon('send', 18)}<span>Ulashish</span></button>
      <button class="btn btn-primary col-span-2" data-go="test/${test.id}">${icon('settings', 18)} Test panelini ochish</button>
    </div>`;
  view.querySelector('#share').onclick = () => shareLink(link, `${test.title} — test kodi: ${test.code}`);
}
