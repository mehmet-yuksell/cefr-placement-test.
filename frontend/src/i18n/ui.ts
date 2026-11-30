/**
 * Strings that only the web interface uses (keyboard hints, the audio player, sharing).
 *
 * Backend-produced text (result cards, notices, error explanations) stays in placement/i18n.py and arrives in
 * messages.json; these are merged on top of it. Placeholders use the same {name} syntax as the rest.
 */
export const uiStrings = {
  tr: {
    shortcuts_title: "Klavye",
    shortcut_choose: "seç",
    shortcut_unsure: "emin değilim",
    shortcut_next: "ileri",
    shortcut_back: "geri",
    audio_label: "Ses kaydı",
    audio_play: "Kaydı dinle",
    audio_play_again: "Bir kez daha dinle",
    audio_playing: "Çalıyor…",
    audio_plays_left: "Kalan dinleme hakkı: {n}",
    audio_no_plays_left: "Dinleme hakkınız bitti.",
    audio_rules: "Kayıt en fazla {n} kez dinlenebilir; ileri sarma ve hız değiştirme kapalıdır.",
    audio_loading: "Kayıt yükleniyor…",
    audio_error: "Kayıt yüklenemedi. Sayfayı yenileyip tekrar deneyin.",
  },
  en: {
    shortcuts_title: "Keyboard",
    shortcut_choose: "choose",
    shortcut_unsure: "not sure",
    shortcut_next: "next",
    shortcut_back: "back",
    audio_label: "Recording",
    audio_play: "Play the recording",
    audio_play_again: "Play it once more",
    audio_playing: "Playing…",
    audio_plays_left: "Plays left: {n}",
    audio_no_plays_left: "No plays left.",
    audio_rules: "The recording can be played at most {n} times; seeking and speed changes are off.",
    audio_loading: "Loading the recording…",
    audio_error: "The recording could not be loaded. Reload the page and try again.",
  },
} as const satisfies Record<"tr" | "en", Record<string, string>>;

export type UiKey = keyof (typeof uiStrings)["tr"];
