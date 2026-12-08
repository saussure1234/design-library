/* インドネシア向けサイトで足した文の訳。i18n.js が読んだ dict-<言語>.js に上書きで足す。
   EN：LLMOHack Indonesia は英語LP（~/llmohack-id/lp-en）、Tumbuhkan はサイト原稿（satu-platform/apps/site/web/copy/home.*.ts）の文。
   ID：Tumbuhkan は原稿どおり。LLMOHack Indonesia の ID は原稿が無いので英語から訳した（※要確認）。 */
(function () {
  var L = (window.I18N || {}).lang;
  var T = {
    en: {
      'AI検索の最適化（LLMO）': 'AI search optimization (LLMO)',
      'お客様に選ばれる理由をはっきりさせ、あらゆる検索に答えるAIに向けて最適化します。インドネシアから、インドネシア語で、ChatGPT・Gemini・Google AIモードにそれぞれ3回ずつ聞いて測ります。':
        'We clarify why customers choose you, and optimize for AI that answers every kind of search. We ask ChatGPT, Gemini and Google AI Mode from Indonesia, in Bahasa Indonesia, three times each.',
      'インドネシアのネットショップ向け': 'For online shops in Indonesia',
      'TumbuhChat・TumbuhOrder・TumbuhUntung・TumbuhTim。お客様とのチャットや注文から、帳簿、勤怠、給与まで。インドネシアのネットショップのための4つの製品で、データはつながっています。':
        'TumbuhChat, TumbuhOrder, TumbuhUntung and TumbuhTim: four products for online shops in Indonesia, from customer chats and orders to bookkeeping, attendance and payroll. The data is connected.',
      'AI検索の最適化（LLMOHack Indonesia）': 'AI search optimization (LLMOHack Indonesia)',
      'ネットショップのツール（Tumbuhkan）': 'Tools for online shops (Tumbuhkan)',
      'サービス一覧 | Samurai Style Indonesia': 'Services | Samurai Style Indonesia',
      '会社概要 | Samurai Style Indonesia': 'About Us | Samurai Style Indonesia',
      '代表者': 'Representative',
      '※要確認': 'To be confirmed',
      'AI検索の最適化（LLMOHack Indonesia）、インドネシアのネットショップ向けツールの提供（Tumbuhkan）': 'AI search optimization (LLMOHack Indonesia) and tools for online shops in Indonesia (Tumbuhkan)'
    },
    id: {
      'AI検索の最適化（LLMO）': 'Optimasi pencarian AI (LLMO)',
      'お客様に選ばれる理由をはっきりさせ、あらゆる検索に答えるAIに向けて最適化します。インドネシアから、インドネシア語で、ChatGPT・Gemini・Google AIモードにそれぞれ3回ずつ聞いて測ります。':
        'Kami memperjelas alasan pelanggan memilih bisnis Anda, lalu mengoptimalkannya untuk AI yang menjawab segala jenis pencarian. Kami bertanya ke ChatGPT, Gemini, dan Google AI Mode dari Indonesia, dalam Bahasa Indonesia, masing-masing tiga kali.',
      'インドネシアのネットショップ向け': 'Untuk toko online di Indonesia',
      'TumbuhChat・TumbuhOrder・TumbuhUntung・TumbuhTim。お客様とのチャットや注文から、帳簿、勤怠、給与まで。インドネシアのネットショップのための4つの製品で、データはつながっています。':
        'TumbuhChat, TumbuhOrder, TumbuhUntung dan TumbuhTim: empat produk untuk toko online di Indonesia, dari chat pelanggan, pesanan, pembukuan sampai absensi dan gaji tim. Datanya saling tersambung.',
      'AI検索の最適化（LLMOHack Indonesia）': 'Optimasi pencarian AI (LLMOHack Indonesia)',
      'ネットショップのツール（Tumbuhkan）': 'Tools untuk toko online (Tumbuhkan)',
      'サービス一覧 | Samurai Style Indonesia': 'Layanan | Samurai Style Indonesia',
      '会社概要 | Samurai Style Indonesia': 'Profil Perusahaan | Samurai Style Indonesia',
      '代表者': 'Perwakilan',
      '※要確認': 'Akan dikonfirmasi',
      'AI検索の最適化（LLMOHack Indonesia）、インドネシアのネットショップ向けツールの提供（Tumbuhkan）': 'Optimasi pencarian AI (LLMOHack Indonesia) dan penyediaan tools untuk toko online di Indonesia (Tumbuhkan)'
    }
  };
  if (!T[L]) return;
  window.I18N_DICT = window.I18N_DICT || {};
  var D = window.I18N_DICT;
  for (var k in T[L]) D[k] = T[L][k];
  /* 社名＝Samurai Style Indonesia：日本の訳から社名だけ差し替えた鍵を足す */
  Object.keys(D).forEach(function (k) {
    if (k.indexOf('サムライスタイル株式会社が上記から') >= 0)
      D[k.replace('サムライスタイル株式会社が上記から', 'Samurai Style Indonesiaが上記から')] = D[k].replace(/Samurai Style (Co\., Ltd\.|Inc\.)|Samurai Style(?! Indonesia)/, 'Samurai Style Indonesia');
  });
})();
