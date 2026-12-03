# -*- coding: utf-8 -*-
"""LPをクライアントに見せる前の機械チェック。

    python3 ~/design-library/check.py <index.html>            5幅で撮って判定
    python3 ~/design-library/check.py <index.html> --ref a.png  選んだ案と並べた画像も作る

★これを通さないとリンクを渡さない（~/.claude/CLAUDE.md のルール）。

判定するのは3つ。目で見て気づけないもの、目で見なくても分かるものだけ。
    ① 横スクロールが出ていないか        document.scrollWidth > innerWidth
    ② 版面からはみ出した要素が無いか      要素の右端 > 画面幅
    ③ 文字が器から溢れて切れていないか    scrollWidth > clientWidth の要素

★撮影は失敗する（画面が1色で塗り潰された画像になる）。
  実測で何度も踏んだので、1色判定で自動リトライする。
★スクロール連動アニメーション（.fx / .hh-in）は headless では発火しないことがある。
  中身が透明のまま撮れて「崩れている」と誤読するので、強制的に .hh-in を付けてから撮る。
"""
import argparse, json, os, re, shutil, subprocess, sys, tempfile
from PIL import Image

WIDTHS = [1440, 1024, 900, 600, 375]
SHOT = os.path.expanduser("~/Desktop/ESL_shogaku_LP/tools/shot.py")
# 🚨 撮影とは別に --dump-dom で検出の中身を読むために直接叩く。
#    画素のマーカーは「赤か緑か」しか運べない。どこの何が何pxずれているかはDOMにしか無い。
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
C = {"g": "\033[32m", "y": "\033[33m", "r": "\033[31m", "b": "\033[1m", "": ""}


def say(s, c=""):
    print(f"{C.get(c,'')}{s}\033[0m" if c else s)


def prep(src, tmp):
    """撮影用のコピーを作る。アニメーションを最後まで進め、計測結果を画面に描かせる。"""
    h = open(src, encoding="utf-8").read()
    probe = """
<script>
addEventListener("load",function(){
  // ★演出を出し切る【前】に記録する。画面より下にある .fx が最初から opacity:1 で
  //   変形も無いなら、スクロールしても何も起きない＝動きが効いていない。
  //   （「リロードすると小学生で英検2級がデフォルトで表示される」で実際に起きた）
  var pre=[];
  document.querySelectorAll(".fx").forEach(function(e){
    var r=e.getBoundingClientRect();
    if(r.top < innerHeight || r.width<4 || r.height<4) return;   // 画面内は出ていて当然
    var s=getComputedStyle(e);
    if(parseFloat(s.opacity)>0.95 && s.transform==="none" && s.clipPath==="none" && pre.length<6)
      pre.push((String(e.className||"").split(" ")[0]||e.tagName)
        +"「"+e.textContent.trim().slice(0,14)+"」");
  });
  // 画面に入ったとき出る演出を全部出し切る（headless では発火しないことがある）
  setInterval(function(){document.querySelectorAll(".fx").forEach(function(e){e.classList.add("hh-in")})},60);
  setTimeout(function(){
    // 🚨 soft はここで宣言する。宣言が後ろにあると、前方で soft.push した瞬間に
    //    「soft は undefined」で probe 全体が死ぬ。マーカーは1つも描かれず、
    //    詳細も空になり、それでも項目は緑に見えた（2026-09-11に踏んだ）。
    var W=innerWidth, out=[], soft=[];
    if(document.documentElement.scrollWidth > W+1)
      out.push("横スクロール scrollWidth="+document.documentElement.scrollWidth+" > "+W);
    var over=[], clip=[];
    function nm(e){
      var c = e.className;
      if (c && c.baseVal !== undefined) c = c.baseVal;   // SVG は SVGAnimatedString
      return (String(c || "").trim().split(/\s+/)[0] || e.tagName);
    }
    // 横スクロールできる器（比較表など）の中は、はみ出していて正常
    function scrollable(e){
      for (var p=e.parentElement; p; p=p.parentElement){
        var s=getComputedStyle(p);
        if (s.overflowX==="auto" || s.overflowX==="scroll") return true;
        // ★外側を切っている器（横に流れ続ける事例など）の中で、器そのものが画面内なら、はみ出した分は見えていない（glassy-z3 2026-11-17）
        if ((s.overflowX==="hidden" || s.overflowX==="clip") && p.getBoundingClientRect().right <= W + 1 && p.getBoundingClientRect().width < W * 1.05) return true;
      }
      return false;
    }
    // ★画面の端で切れている部品（2026-11-19 Satu Inbox：FVの製品画面が右へはみ出し、外側の overflow:hidden で切られていた。
    //   横スクロールが出ないので「横スクロール」も「消えている中身」も通り、画面では切れていた）。
    //   文字・画像・動画・SVG が画面の左右の外へ出ていたら数える。横スクロールの器（overflow:auto/scroll）の中と、
    //   画面より狭い窓（流れる帯など、幅が画面の98%未満で overflow を切る器）の中は意図なので除く。
    var cut=[];
    (function(){
      function legit(e){
        for (var q=e.parentElement; q; q=q.parentElement){
          var sq=getComputedStyle(q);
          if (sq.overflowX==="auto"||sq.overflowX==="scroll") return true;
          if ((sq.overflowX==="hidden"||sq.overflowX==="clip") && q.getBoundingClientRect().width < W*0.98 && q.getBoundingClientRect().right <= W+1 && q.getBoundingClientRect().left >= -1) return true;
          // 横に流れ続ける帯（アニメーションで動く器）の中は、端で切れるのが意図（glassy-z3 の事例の帯）
          if (sq.animationName && sq.animationName!=="none" && q.children.length>=3) return true;
        }
        return false;
      }
      document.querySelectorAll("body *").forEach(function(e){
        if (cut.length>=6) return;
        if (e.tagName==="VIDEO" || e.closest("video")) return;   // 動画は透明な余白ごと箱が大きい（glassy-z3 のFV）ので箱では判定しない
        var isMedia = /^(IMG|CANVAS|IFRAME)$/.test(e.tagName) || (e.tagName.toLowerCase()==="svg" && !(e.parentElement && e.parentElement.closest("svg")));
        var own=""; if(!isMedia && !(e instanceof SVGElement)) e.childNodes.forEach(function(n){ if(n.nodeType===3) own+=n.nodeValue; });
        var s=getComputedStyle(e);
        // 地・影・枠線のある箱（カード・製品画面の枠など）も数える。画面幅いっぱいの節の地は意図なので除く
        var bgm=s.backgroundColor.match(/rgba?\(([^)]+)\)/), bga=bgm?(bgm[1].split(",")[3]===undefined?1:parseFloat(bgm[1].split(",")[3])):0;
        var isPanel = !isMedia && !(e instanceof SVGElement) && (bga>0.5 || s.boxShadow!=="none" || parseFloat(s.borderTopWidth)>0) && e.getBoundingClientRect().width < W*0.95 && s.pointerEvents!=="none";
        if (!isMedia && !isPanel && own.trim().length<2) return;
        if (s.position==="fixed"||s.display==="none"||s.visibility==="hidden"||parseFloat(s.opacity)<0.05) return;
        for (var a=e.parentElement; a; a=a.parentElement){ var sa=getComputedStyle(a); if (sa.display==="none"||sa.visibility==="hidden"||parseFloat(sa.opacity)<0.05||sa.position==="fixed") return; }
        var r=e.getBoundingClientRect(); if (r.width<8||r.height<8) return;
        if ((r.right>W+2 || r.left<-2) && !legit(e))
          { cut.push(nm(e)+(own.trim()?"「"+own.trim().slice(0,12)+"」":"（"+e.tagName.toLowerCase()+"）")+" 左"+Math.round(r.left)+"・右"+Math.round(r.right)); }
      });
    })();
    if (cut.length) out.push("画面の端で切れている: "+cut.join(" / "));
    document.querySelectorAll("body *").forEach(function(e){
      if (e instanceof SVGElement) return;               // 装飾のSVGは対象外
      var s = getComputedStyle(e);
      if (s.position==="fixed" || s.display==="none" || s.visibility==="hidden" || s.opacity==="0") return;
      // ★見るのは「文字を直接持つ要素」だけ。
      //   器や装飾は画面いっぱいに広げたり中身を切ったりするのが正しいので、拾うと誤検出になる。
      var txt = "";
      e.childNodes.forEach(function(n){ if (n.nodeType===3) txt += n.nodeValue; });
      if (!txt.trim()) return;
      var r = e.getBoundingClientRect();
      if (r.width < 2 || r.height < 2) return;
      if (r.right > W + 1 && !scrollable(e) && over.length < 6)
        over.push(nm(e) + "「" + txt.trim().slice(0,12) + "」右端" + Math.round(r.right));
      var hid = (s.overflow==="hidden" || s.overflowY==="hidden" || s.overflowX==="hidden");
      if (hid && !scrollable(e) && (e.scrollHeight > e.clientHeight + 4 || e.scrollWidth > e.clientWidth + 4) && clip.length < 6)
        clip.push(nm(e) + "「" + txt.trim().slice(0,12) + "」が枠から溢れて切れている");
    });
    // ★短いコピーで最終行が1〜2文字だけ落ちる「孤立行」。
    //   実機で「改行が意味わからん」と言われる原因。本文の長文は自然なので除外。
    var orphan=[];
    document.querySelectorAll("body *").forEach(function(e){
      var s=getComputedStyle(e);
      if(s.display==="none"||s.visibility==="hidden") return;
      // 見るのは段落と見出しだけ。li/td/span は器の都合で折れるのが自然
      if(!/^(P|H1|H2|H3|H4)$/.test(e.tagName)) return;
      var t=""; e.childNodes.forEach(function(n){ if(n.nodeType===3) t+=n.nodeValue });
      t=t.trim();
      // 🚨 40字で切っていたので、長文の最後に「ん。」だけ落ちるのを一切拾えなかった
      //    （2026-09-11、実測で scompare__close 55/1186px＝4.6%、sflow__note 33/942px＝3.5%）。
      //    長文は行が埋まるので誤検出しやすい。→ 長文だけ基準を厳しくして拾う。
      var lim = t.length>40 ? 0.12 : 0.22;
      // 🚨 読点で区切った【列挙】は散文ではない。どの幅でも最後の行に1語だけ残るのが
      //    普通で、直しようがない（2026-09-11、「よく出るご要望」の11語で幅ごとに
      //    順番に赤が出て、追いかけるほど語を削るしかなくなった）。
      //    見分け方：読点が4つ以上あって句点が無い＝列挙。
      if((t.match(/、/g)||[]).length>=4 && t.indexOf("。")<0) return;
      if(t.length<8) return;
      // 器（flex/grid）を selectNodeContents すると行でない矩形が並ぶ。中に箱があるものは見ない
      if(e.querySelector("div,figure,ul,ol,table")) return;
      // 長文が <span>/<br> で区切られていると、断片だけ短く見える。親で判定して除く
      if(t.length<=40 && e.parentElement
         && e.parentElement.textContent.trim().length > 80) return;
      var rg=document.createRange(); rg.selectNodeContents(e);
      var rs=[].slice.call(rg.getClientRects()).filter(function(r){return r.width>1&&r.height>1});
      if(rs.length<2) return;
      var ws=rs.map(function(r){return r.width});
      var mx=Math.max.apply(null,ws), last=ws[ws.length-1];
      // 狭い器（カード・表のセル）の中で折れるのは自然。広い場所のものだけ見る
      if(mx < W*0.55) return;
      if(e.closest("table")) return;                 // 表の中は器の都合で折れる
      if(last < mx*lim && orphan.length<6)
        orphan.push("「"+t.slice(0,18)+"」最終行"+Math.round(last)+"/"+Math.round(mx)+"px");
    });
    if(orphan.length) out.push("最終行が1〜2文字だけ落ちている: "+orphan.join(" / "));

    // ★同じ役割で横に並ぶ要素（比較表の見出し・カード）の【中身の大きさ】が揃っているか。
    //   ロゴだけ極端に小さい、注記だけ大きい、を拾う。過去FBで最多の観点。
    var scale=[];
    function inner(e){                       // その要素の「中身の実寸」
      var im=e.querySelector("img,svg");
      if(im) return im.getBoundingClientRect().height;
      return parseFloat(getComputedStyle(e).fontSize)||0;
    }
    document.querySelectorAll("body *").forEach(function(par){
      var ch=[].slice.call(par.children).filter(function(c){
        var s=getComputedStyle(c); if(s.display==="none") return false;
        var r=c.getBoundingClientRect(); return r.width>20&&r.height>10;
      });
      if(ch.length<2||ch.length>6) return;
      // ★役割が同じもの同士でだけ比べる。ロゴとボタンのように役目が違うものは対象外
      var key=function(c){var s=String(c.className||"").split(" ")[0];return s.replace(/--.*$/,"")||c.tagName};
      var k0=key(ch[0]); if(!ch.every(function(c){return key(c)===k0})) return;
      var top=ch[0].getBoundingClientRect().top;
      if(!ch.every(function(c){return Math.abs(c.getBoundingClientRect().top-top)<12})) return; // 横並びだけ
      var vs=ch.map(inner).filter(function(v){return v>0});
      if(vs.length<2) return;
      var mx=Math.max.apply(null,vs), mn=Math.min.apply(null,vs);
      if(mx/mn>1.8 && scale.length<5){
        var sm=ch[vs.indexOf(mn)];
        scale.push((sm.className&&String(sm.className).split(" ")[0]||sm.tagName)
          +"「"+(sm.textContent.trim().slice(0,10)||"画像")+"」"+Math.round(mn)+"px ／ 隣は"+Math.round(mx)+"px");
      }
    });
    if(scale.length) soft.push("［参考］横に並ぶ要素で大きさに差: "+scale.join(" / "));

    // ★文字が読めない：何かに覆われている／地と同系色で沈んでいる
    function lum(c){
      var m=c.match(/\d+/g); if(!m) return null;
      var v=m.slice(0,3).map(function(x){x/=255;return x<=.03928?x/12.92:Math.pow((x+.055)/1.055,2.4)});
      return .2126*v[0]+.7152*v[1]+.0722*v[2];
    }
    // ★背景がグラデーションや画像だと色で判定できない（白文字がオレンジのボタンに
    //   乗っているのに「白地に白」と誤判定した）。そういう要素は見送る。
    function bg(e){
      for(var p=e;p;p=p.parentElement){
        var s=getComputedStyle(p);
        if(s.backgroundImage&&s.backgroundImage!=="none") return null;
        var c=s.backgroundColor;
        if(c&&c!=="rgba(0, 0, 0, 0)"&&!/, 0\)$/.test(c)) return c;
      }
      return "rgb(255,255,255)";
    }
    var unread=[];
    document.querySelectorAll("body *").forEach(function(e){
      if(!/^(P|H1|H2|H3|H4|SPAN|A|LI|EM|B|STRONG)$/.test(e.tagName)) return;
      var s=getComputedStyle(e);
      if(s.display==="none"||s.visibility==="hidden"||parseFloat(s.opacity)<0.9) return;
      var t=""; e.childNodes.forEach(function(n){ if(n.nodeType===3) t+=n.nodeValue });
      t=t.trim(); if(t.length<3) return;
      var r=e.getBoundingClientRect();
      if(r.width<8||r.height<8) return;
      var bgc=bg(e); if(bgc===null) return;
      var f=lum(s.color), b=lum(bgc);
      if(f!==null&&b!==null){
        var cr=(Math.max(f,b)+.05)/(Math.min(f,b)+.05);
        if(cr<1.35&&unread.length<5) unread.push("「"+t.slice(0,12)+"」地と同系色（比 "+cr.toFixed(1)+"）");
      }
    });
    if(unread.length) soft.push("［参考］地と近い色の文字: "+unread.join(" / "));
    if(pre.length) out.push("最初から見えている（スクロール演出が効いていない）: "+pre.join(" / "));
    if(over.length) out.push("文字が画面外へ: "+over.join(" / "));
    if(clip.length) out.push("文字が切れている: "+clip.join(" / "));

    /* ★ここから下は soft（幅の合否は変えない。見立てとして出すだけ） */

    // ★明示的な <br> で切ったコピーの「余り」。
    //   Chrome でぴったり収まっていても、実機Safariは字が数%広いので溢れて1行増える。
    //   実際に3回起きている（「から、」が行頭／CTA注記が3行／4行に割れる）。
    var tight=[];
    document.querySelectorAll("p,span,h1,h2,h3,h4").forEach(function(e){
      if(!e.querySelector("br")) return;
      var s=getComputedStyle(e);
      if(s.display==="none"||s.visibility==="hidden") return;
      var par=e.parentElement; if(!par) return;
      var ps=getComputedStyle(par);
      var avail=par.getBoundingClientRect().width
              - parseFloat(ps.paddingLeft) - parseFloat(ps.paddingRight);
      // ★狭い器（カード・表のセル）の中で折れるのは自然。広い場所の短いコピーだけ見る。
      //   （orphan-line で同じ誤検出を踏んだので、同じ物差しを使う）
      if(avail < W*0.45) return;
      if(e.closest("table")) return;
      if(e.textContent.trim().length > 60) return;   // 本文の長文は対象外
      // ★display:none の <br>（幅ごとに出し分けている改行）は改行しない。
      //   これを数えると「実際は1行なのに2つに割れている」と誤って測る。
      // 🚨 区間の中に折り位置（<wbr> か .nb が2つ以上）があるなら、実機で数%広くても
      //    意味の切れ目で1行下がるだけ＝崩れない。折り位置が無い区間だけが危ない
      //    （2026-09-11、h1の「翻訳（デザイン）します」で余り2%が出たが、wbr を
      //     入れれば実害は無いのに赤が消えなかった）。
      var segs=[], cur="", curOK=false, oks=[];
      e.childNodes.forEach(function(n){
        if(n.nodeName==="BR" && getComputedStyle(n).display!=="none"){
          segs.push(cur); oks.push(curOK); cur=""; curOK=false;
        } else {
          cur+=n.textContent;
          if(n.nodeName==="WBR") curOK=true;
          if(n.nodeType===1 && n.querySelector && n.querySelector("wbr")) curOK=true;
        }
      });
      segs.push(cur); oks.push(curOK);
      var keep=[];
      segs.forEach(function(x,i){ if(x.trim()) keep.push({t:x.trim(), ok:oks[i]}) });
      if(keep.length<2) return;
      segs=keep.map(function(x){return x.t});
      var m=document.createElement("span");
      m.style.cssText="position:absolute;visibility:hidden;white-space:nowrap;left:-9999px";
      m.style.fontFamily=s.fontFamily; m.style.fontSize=s.fontSize;
      m.style.fontWeight=s.fontWeight; m.style.letterSpacing=s.letterSpacing;
      document.body.appendChild(m);
      keep.forEach(function(kk){
        if(kk.ok) return;                  // 区間の中で折れるので実機でも崩れない
        var tx=kk.t;
        m.textContent=tx;
        var w=m.getBoundingClientRect().width, sl=(avail-w)/avail;
        // 🚨 余りがマイナス＝その区間は今の幅ですでに折れている。<wbr> が入っていれば
        //    意味の切れ目で折れているので、これは「明示改行のせいで1行増える」話では
        //    ない。ここを一緒に報せると、スマホ幅で必ず赤が出て見なくなる
        //    （2026-09-11、375pxで「余り-19%」と出したのが誤検出だった）。
        //    白紙に戻して: 1行に収まっているのに余りが薄い区間だけを警告する。
        if(sl>=0 && sl<0.10 && tight.length<6)
          tight.push("「"+tx.slice(0,14)+"」"+Math.round(w)+"/"+Math.round(avail)
                     +"px（余り"+Math.round(sl*100)+"%）");
        // ただし折り返せない指定（nowrap）で溢れているなら、それは欠陥。
        if(sl<0 && /nowrap|pre$/.test(s.whiteSpace) && tight.length<6)
          tight.push("「"+tx.slice(0,14)+"」"+Math.round(w)+"/"+Math.round(avail)
                     +"px（nowrapで溢れている）");
      });
      m.remove();
    });
    if(tight.length) soft.push("明示改行の余りが1割未満＝実機Safariで1行増える: "+tight.join(" / "));

    // ★埋め込み動画が小さいと、YouTube は右側のボタン（全画面・設定）を落とす。
    //   「スマホで大きい画面にするボタンが無い」の正体。
    var vid=[];
    document.querySelectorAll("[data-yt],iframe").forEach(function(e){
      var r=e.getBoundingClientRect();
      if(r.width<4) return;
      var why=[];
      if(r.width<280) why.push("幅"+Math.round(r.width)+"px（280px未満だと全画面ボタンが出ない）");
      var al=e.getAttribute&&e.getAttribute("allow");
      if(e.tagName==="IFRAME" && al && al.indexOf("fullscreen")<0)
        why.push("allow に fullscreen が無い");
      if(why.length && vid.length<4) vid.push(why.join(" / "));
    });
    if(vid.length) soft.push("動画の全画面ボタンが出ない条件: "+vid.join(" ／ "));
    // ── 高さ・位置の揃い（2026-09-11 実装）
    //   きっかけ：SHAREの比較2箱が 左243.7 / 右363.1 で119.4px違っていたのに、
    //   この項目は「未判定」しか出しておらず、見つけたのは人だった。
    //   物差し：同じ親の直下で横に並ぶ（＝縦位置が重なる）兄弟の、上端と下端の差。
    //   🚨 4px までは字送りの丸めで出るので通す。5px 以上を拾う。
    //   🚨 grid/flex で意図的に高さを変えている列（align-items:start 等）も拾う。
    //      それが今回の SHARE の原因そのものだったので、除外しない。
    //   🚨 最初に書いた版は「上限6件」で先に雑音が埋まり、本命の119pxに届かなかった。
    //      2つ直した：①同種の兄弟だけ見る（タグ＋第1クラスが全員そろっているもの。
    //      アイコンと本文のような別物の対を除ける）②全部集めて差の大きい順に並べる。
    //   🚨 閾値は8px。過去FBの実測が 19px（人・AIの開始点）と 119px（比較の2箱）なので、
    //      5pxだと字送りの丸めまで拾って雑音になる。
    var alignAll=[];
    document.querySelectorAll("body *").forEach(function(par){
      var ks=[].slice.call(par.children).filter(function(e){
        if(e instanceof SVGElement) return false;
        var s=getComputedStyle(e);
        if(s.display==="none"||s.visibility==="hidden"||s.position==="absolute") return false;
        // 🚨 inline の span は「横に並ぶ要素」ではない。段落の中で折り返すと
        //    2行にまたがった箱になり、隣の span と上端が1行分ずれる。それを
        //    「揃っていない」と報せるのは誤検出（2026-09-11、strans__nb で48px差）。
        if(s.display==="inline") return false;
        var r=e.getBoundingClientRect();
        return r.width>60 && r.height>40;
      });
      if(ks.length<2 || ks.length>6) return;
      var key=function(e){return e.tagName+"."+nm(e)};
      var kinds={}; ks.forEach(function(e){kinds[key(e)]=1});
      if(Object.keys(kinds).length!==1) return;                    // 同種でないものの対は見ない
      var rs=ks.map(function(e){return e.getBoundingClientRect()});
      // 横に並んでいる＝縦の範囲が重なっている、かつ左端が違う
      for(var i=1;i<rs.length;i++){
        if(rs[i].left <= rs[i-1].left + 4) return;                 // 縦積み
        if(rs[i].top > rs[i-1].bottom - 8) return;                 // 段が違う
      }
      var tops=rs.map(function(r){return r.top}), bots=rs.map(function(r){return r.bottom});
      var dt=Math.max.apply(null,tops)-Math.min.apply(null,tops);
      var db=Math.max.apply(null,bots)-Math.min.apply(null,bots);
      var d=Math.max(dt,db);
      if(d>=8) alignAll.push({d:d, s:nm(par)+" の"+ks.length+"つ("+key(ks[0])+"): 上端差"
        +Math.round(dt)+"px / 下端差"+Math.round(db)+"px"});
    });
    alignAll.sort(function(a,b){return b.d-a.d});
    var align=alignAll.slice(0,6).map(function(x){return x.s});
    //   🚨 out（＝リンクを止める）に入れてはいけない。棒グラフのように「高さが違うことが
    //      意味を持つ」並びがあり、実際に /4 で bars の72px差を誤検出した。
    //      止めるのは「機械が実測で崩れている」ものだけ（checklist の決めごと）。
    //      ここは見立てとして出し、直すかどうかは人が決める。
    if(align.length) soft.push("横に並ぶ要素の高さ・位置がそろっていない（差の大きい順）: "+align.join(" / "));

    // ── 節をまたいだ見出しの不統一（2026-09-11 追加）
    //   きっかけ：「FVのバランスが悪い／キーメッセージが大きすぎる」（ADS 2026-09-09）。
    //   原因を実測で追ったら、節見出しが節ごとに別の級数・太さになっていた。
    //   直したときトークン（--h2-w / --h2-lh / --h2-ls）を足したので、いまは統一されている。
    //   🚨 ジャンプ率（隣接する級数の比）は試したが物差しにならなかった。
    //      ページ全体の級数を並べると 20/15/13.5/13/12.5/11 のように細かく、
    //      1.4を超える組が「本文と見出し」なのか「不統一」なのか区別できない。
    //      役割が同じもの（section 直下の h2）だけを見るほうが確実。
    var h2m = {};
    document.querySelectorAll("section h2").forEach(function(e){
      var st=getComputedStyle(e);
      if(st.display==="none"||st.visibility==="hidden") return;
      var t=e.textContent.trim(); if(t.length<2) return;
      var k=Math.round(parseFloat(st.fontSize))+"px/"+st.fontWeight
            +"/行送り"+Math.round(parseFloat(st.lineHeight));
      (h2m[k]=h2m[k]||[]).push(t.slice(0,12));
    });
    var h2k=Object.keys(h2m);
    if(h2k.length>1){
      h2k.sort(function(a,b){return h2m[b].length-h2m[a].length});
      soft.push("節見出しが節ごとに違う（"+h2k.length+"種類）: "
        + h2k.map(function(k){return k+" ×"+h2m[k].length+"「"+h2m[k][0]+"」"}).join(" / "));
    }

    // ── 地との差（罫・枠だけ。2026-09-11 追加）
    //   きっかけ：見出し下の .s-notch が白地に対して比1.26で、実質見えていなかった。
    //   🚨 文字のコントラストは上の unread（閾値1.35）で既に見ている。ここを4.5に
    //      上げようとして25件の偽陽性を出した（濃色地がグラデーションで backgroundColor が
    //      透明なため、白文字を「白地に白」と誤判定した）。既存の bg() は
    //      グラデーションのとき null を返して判定を見送る作りなので、それを使う。
    //   🚨 既存が見ているのは文字要素（P/H1-H4/SPAN/A/LI/EM/B/STRONG）だけ。
    //      1pxの罫・<i>・<hr> は対象外だった。そこがまさに抜けていた穴。
    //   物差し：高さ4px以下・幅24px以上の面（＝罫）で、地との比が1.35未満。
    //   🚨 最初 3.0（WCAG 1.4.11）にしたら11件出て、全部「本物だが普通の設計」だった
    //      （#cdd4dc の罫を白地に＝比1.5。薄い1px罫は正常な組み方）。
    //      3.0 は「部品や状態を見分けるための線」の基準で、装飾の区切り罫には厳しすぎる。
    //      既存の文字判定（unread）が使っている 1.35 に合わせる。ここは
    //      「意味を持っているのに見えていない」ものだけを拾いたい（.s-notch は1.26）。
    //   🚨 罫だけでは足りなかった。過去FBに「CTAが地の緑と同色で埋もれている」
    //      （ESL 2026-09-07）があり、これは「面」＝ボタン・バッジの塗りが地と同色の話。
    //      罫（高さ4px以下）だけ見ていると拾えない。面も同じ物差しで見る。
    var lowc=[];
    document.querySelectorAll("hr, i, span, div, li, a, button").forEach(function(e){
      if(lowc.length>=6) return;
      if(e instanceof SVGElement) return;
      var s=getComputedStyle(e);
      if(s.display==="none"||s.visibility==="hidden"||parseFloat(s.opacity)<0.5) return;
      var r=e.getBoundingClientRect();
      if(r.width<24) return;
      var c=s.backgroundColor;
      if(!c || c==="rgba(0, 0, 0, 0)" || /, 0\)$/.test(c)) return;
      var bgc=bg(e.parentElement||e); if(bgc===null) return;  // グラデーションは見送る
      var f=lum(c), b=lum(bgc);
      if(f===null||b===null) return;
      var cr=(Math.max(f,b)+0.05)/(Math.min(f,b)+0.05);
      if(cr>=1.35) return;
      var thin = r.height<=4 && r.height>=1;
      if(thin && !e.textContent.trim()){
        lowc.push("罫 "+nm(e)+"（幅"+Math.round(r.width)+"px）比"+cr.toFixed(2)+"（地とほぼ同じ＝見えていない）");
      } else if(!thin && r.height>=24 && r.height<=140 && e.textContent.trim().length>=2
                && /^(A|BUTTON)$/.test(e.tagName)
                // 🚨 塗りが地と同色でも、影や枠があれば人には分かる。色の比だけで
                //    落とすと偽陽性になる（2026-09-11、罫を使わない約束のボタンで踏んだ）。
                && s.boxShadow==="none" && parseFloat(s.borderTopWidth)<0.5
                && s.outlineStyle==="none"){
        // 面はボタン・リンクの塊だけ。div を全部見ると入れ子で同じ地を何度も数える
        lowc.push("面 "+e.tagName.toLowerCase()+"."+nm(e)+"「"
          +e.textContent.trim().slice(0,12)+"」比"+cr.toFixed(2)+"（塗りが地と同色＝埋もれている）");
      }
    });
    if(lowc.length) soft.push("地との差が小さくて沈んでいる罫・面: "+lowc.join(" / "));

    // ★判定は画像からしか読めないので、項目ごとに16pxの色マーカーを左上に並べる。
    // ── 文字の色と地の色の比（単色の地のときだけ測る）
    //   🚨 2026-09-13、ブランドの主役色を明るいピースグリーン(#5AB651)に変えたら、
    //      その色を文字色に使っていた21箇所が白地で2.55になり、読めなくなった。
    //      罫と面しか見ていなかったので検査は全部通った。
    //   🚨 以前、文字の比を4.5で全部見たら偽陽性25件（地がグラデーションや写真で、
    //      backgroundColor が透明＝白と誤認）。→ 地に画像・グラデーションが1つでも
    //      あれば測らない。単色の地が確定したときだけ測る。
    //   ★基準：大きい文字（24px以上／18.66px以上の太字）は3.0、それ以外は4.5
    // 🚨 色の関数はこの判定の中で持つ。ほかの判定の関数名（lum/bg）を当てにしない。
    //    存在しない cRatio を呼んで ReferenceError でプローブ全体が落ち、全項目の
    //    結果が書かれなかった（2026-09-13、足した直後に踏んだ）。
    function tcLum(c){var v=c.map(function(x){x/=255;return x<=0.03928?x/12.92:Math.pow((x+0.055)/1.055,2.4)});
      return 0.2126*v[0]+0.7152*v[1]+0.0722*v[2];}
    function tcRatio(a,b){var x=tcLum(a),y=tcLum(b);return (Math.max(x,y)+0.05)/(Math.min(x,y)+0.05);}
    var lowtxt=[], seenLow={};
    function solidBg(e){
      for(var p=e;p;p=p.parentElement){
        var sp=getComputedStyle(p);
        if(sp.backgroundImage&&sp.backgroundImage!=="none") return null;   // 画像・グラデの地は測らない
        var c=cRgbA(sp.backgroundColor);
        if(c&&c[3]>=0.99) return c.slice(0,3);
        if(c&&c[3]>0.02) return null;                                         // 半透明の重なりは測らない
      }
      return [255,255,255];
    }
    function cRgbA(str){var m=String(str).match(/rgba?\(([^)]+)\)/); if(!m) return null;
      var a=m[1].split(",").map(parseFloat); return [a[0],a[1],a[2],a.length>3?a[3]:1];}
    document.querySelectorAll("body *").forEach(function(e){
      if(lowtxt.length>=8) return;
      if(e instanceof SVGElement) return;
      var st=getComputedStyle(e);
      if(st.display==="none"||st.visibility==="hidden"||parseFloat(st.opacity)<0.95) return;
      var own=""; [].forEach.call(e.childNodes,function(n){if(n.nodeType===3) own+=n.nodeValue});
      own=own.trim(); if(own.length<2) return;
      var fg=cRgbA(st.color); if(!fg||fg[3]<0.95) return;
      var bgc=solidBg(e); if(!bgc) return;
      var fs=parseFloat(st.fontSize), fw=parseInt(st.fontWeight,10)||400;
      var big=(fs>=24)||(fs>=18.66&&fw>=700);
      var need=big?3.0:4.5;
      var rt=tcRatio(fg.slice(0,3),bgc);
      if(rt<need){
        var key=nm(e)+st.color;
        if(seenLow[key]) return; seenLow[key]=1;
        lowtxt.push(nm(e)+"「"+own.slice(0,12)+"」比"+rt.toFixed(2)+"（基準"+need+"）");
      }
    });
    if(lowtxt.length) out.push("文字が地に沈んで読めない: "+lowtxt.join(" / "));

    // ── 文字が写真に被っていないか
    //   🚨 これが無くて見落とした（2026-09-13）。FVの本文が写真に41px被っていたのに、
    //      画面外ではないのでレスポンシブ、欠落ではないので消えた中身、どちらも通った。
    //      「実機スマホ」の説明に"被り"と書いてあるのに、機械は見ていなかった。
    //   ★判定：文字の行の矩形と、写真（img/video/picture）の矩形が縦横とも重なる。
    //      背景として敷いた写真（absolute で後ろ・文字が前）は意図した重ねなので除く。
    var ovl=[];
    var medias=[].slice.call(document.querySelectorAll("img,video,picture")).filter(function(m){
      var st=getComputedStyle(m), r=m.getBoundingClientRect();
      if(st.display==="none"||st.visibility==="hidden"||r.width<80||r.height<60) return false;
      // 背景として後ろに敷いたもの（position:absolute で z が低い）は対象外
      for(var q=m; q&&q!==document.body; q=q.parentElement){
        var sq=getComputedStyle(q);
        if(sq.position==="absolute"&&(sq.zIndex==="auto"||parseInt(sq.zIndex,10)<=0)) return false;
      }
      return true;
    });
    if(medias.length){
      document.querySelectorAll("p,h1,h2,h3,li,dd,td,span").forEach(function(e){
        if(ovl.length>=6) return;
        var st=getComputedStyle(e);
        if(st.display==="none"||st.visibility==="hidden") return;
        var own=""; [].forEach.call(e.childNodes,function(n){if(n.nodeType===3) own+=n.nodeValue});
        if(own.trim().length<2) return;
        if(e.closest("figure")||e.closest("figcaption")) return;   // 写真の中の字は意図
        // ★閉じた details の中身は画面に出ていない。なのに Chrome は架空の矩形（本来より約2,000px下）を返し、
        //   そこにある別の写真と「被り」と数えていた（esl-col3 実績カードの「くわしく」、2026-11-18）
        var cd=e.closest("details"); if(cd&&!cd.open&&!e.closest("summary")) return;
        // ★読み上げ用の見えない文字（1px に縮めて clip で隠したもの）は画面に出ていない。
        //   文字の矩形は縮まないので「被り」と数えていた（esl-col1 の特徴カードの飛び先リンク、2026-11-17）
        var eb=e.getBoundingClientRect(); if(eb.width<=2||eb.height<=2) return;
        // 🚨 親が overflow で切っている部分は画面に出ていない。畳んだ長文（高さを絞った器）の中の
        //    段落を、隠れているのに「被り」と数えていた（2026-09-14、B2C版テンプレの保護者の声・
        //    375px で次の人の写真に69px）。行の矩形を、切っている親の矩形で削ってから比べる
        var clips=[];
        for(var ca=e.parentElement; ca&&ca!==document.body; ca=ca.parentElement){
          var sca=getComputedStyle(ca);
          if(sca.overflowX!=="visible"||sca.overflowY!=="visible") clips.push(ca.getBoundingClientRect());
        }
        var rg=document.createRange(); rg.selectNodeContents(e);
        [].slice.call(rg.getClientRects()).forEach(function(tr0){
          var tr={left:tr0.left,right:tr0.right,top:tr0.top,bottom:tr0.bottom};
          clips.forEach(function(c){
            tr.left=Math.max(tr.left,c.left); tr.right=Math.min(tr.right,c.right);
            tr.top=Math.max(tr.top,c.top); tr.bottom=Math.min(tr.bottom,c.bottom);
          });
          tr.width=tr.right-tr.left;
          if(ovl.length>=6||tr.width<4||tr.bottom-tr.top<2) return;
          medias.forEach(function(m){
            if(m.contains(e)||e.contains(m)) return;
            var mr=m.getBoundingClientRect();
            var ox=Math.min(tr.right,mr.right)-Math.max(tr.left,mr.left);
            var oy=Math.min(tr.bottom,mr.bottom)-Math.max(tr.top,mr.top);
            // ★写真の手前に置いた不透明な箱（白いカード等）の上の文字は、写真の上の文字ではない。
            //   箱が写真より手前にあることを、重なりの中心で一番上にある要素で確かめる（Satu Inbox のFVの注文カード、2026-11-19）
            if(ox>6&&oy>6){
              var ob=null;
              for(var q=e; q&&q!==document.body; q=q.parentElement){
                var bc=getComputedStyle(q).backgroundColor, mm=bc.match(/rgba?\(([^)]+)\)/);
                var al=mm?(mm[1].split(",")[3]===undefined?1:parseFloat(mm[1].split(",")[3])):0;
                if(al>=.95){ ob=q; break; }
              }
              if(ob && !ob.contains(m)){
                var cx=(Math.max(tr.left,mr.left)+Math.min(tr.right,mr.right))/2, cy=(Math.max(tr.top,mr.top)+Math.min(tr.bottom,mr.bottom))/2;
                var hit=document.elementFromPoint(cx,cy);
                if(hit && ob.contains(hit)) return;
              }
            }
            if(ox>6&&oy>6&&ovl.length<6){
              ovl.push(nm(e)+"「"+own.trim().slice(0,14)+"」が写真に"+Math.round(ox)+"px被っている");
            }
          });
        });
      });
    }
    if(ovl.length) out.push("文字が写真に被っている: "+ovl.join(" / "));

    // ── 両端揃えで字間が広がりすぎていないか
    //   🚨 これが無くて見落とした（2026-09-22）。孤立行を直すために最後の文節を
    //      nb（inline-block）で囲んだら、その前の行が両端揃えで引き伸ばされ、
    //      1文字あたり6.2px（18pxの字に対して35%）広がった。So「字の間隔が広い」。
    //   ★測り方：広がった分は文字と文字の隙間ではなく【各文字の送り幅】に入る。
    //      同じ段落を text-align:left にして測り直し、1文字あたりの差の中央値を見る。
    //      2.5px/字（18pxで14%）以上で赤。均等に広がった行だけが出る。
    var wide=[], seenW=0;
    (function(){
      function chs(el){
        var tn=[], o=[];
        (function walk(n){ [].forEach.call(n.childNodes,function(c){
            if(c.nodeType===3) tn.push(c); else if(c.nodeType===1) walk(c); }); })(el);
        tn.forEach(function(t,ti){
          for(var i=0;i<t.nodeValue.length;i++){
            if(/\s/.test(t.nodeValue[i])) continue;
            var r=document.createRange(); r.setStart(t,i); r.setEnd(t,i+1);
            var b=r.getClientRects()[0]; if(!b||b.width<=0) continue;
            o.push({k:ti+":"+i, top:Math.round(b.top), w:b.width, c:t.nodeValue[i]});
          }
        });
        return o;
      }
      document.querySelectorAll("p,li,dd,td,summary,h4").forEach(function(el){
        if(wide.length>=4||seenW>2600) return;
        var st=getComputedStyle(el);
        if(st.textAlign!=="justify") return;                 // 広がるのは両端揃えだけ
        if(st.display==="none"||st.visibility==="hidden") return;
        var a=chs(el); if(a.length<12) return;
        seenW+=a.length;
        var ta=el.style.textAlign, tj=el.style.textJustify;
        el.style.textAlign="left"; el.style.textJustify="auto";
        el.offsetHeight;
        var nat={}; chs(el).forEach(function(c){ nat[c.k]=c.w; });
        el.style.textAlign=ta; el.style.textJustify=tj;
        var g={};
        a.forEach(function(c){ if(nat[c.k]!==undefined) (g[c.top]=g[c.top]||[]).push({d:c.w-nat[c.k],c:c.c}); });
        Object.keys(g).forEach(function(k){
          var L=g[k]; if(L.length<6||wide.length>=4) return;
          var d=L.map(function(x){return x.d}).sort(function(p,q){return p-q});
          var med=d.length%2 ? d[(d.length-1)/2] : (d[d.length/2-1]+d[d.length/2])/2;
          if(med>=2.5) wide.push(nm(el)+"「"+L.map(function(x){return x.c}).join("").slice(0,14)+"」1字あたり"+med.toFixed(1)+"px（字は"+parseFloat(st.fontSize).toFixed(0)+"px）");
        });
      });
    })();
    if(wide.length) out.push("両端揃えで字間が広がっている: "+wide.join(" / "));

    // ── 表のセルから文字がはみ出して、隣の列の文字に重なっていないか
    //   🚨 これが無くて見落とした（2026-09-22、suzuki-ark4 のコンサート表）。
    //      セルが white-space:nowrap で、中の札「YouTube LIVE配信予定」が列の外へ出て
    //      隣の「内容」の文字に重なった。写真との被りしか見ていないので「被り」は通り、
    //      表自体が overflow:hidden で切れるので「横スクロール」にも出なかった。
    //   ★判定：td/th の中の文字の行の矩形が、そのセルの矩形より左右に4pxを超えて出ている。
    var cellov=[];
    document.querySelectorAll("td,th").forEach(function(c){
      if(cellov.length>=6) return;
      var cr=c.getBoundingClientRect(); if(cr.width<8) return;
      [c].concat([].slice.call(c.querySelectorAll("*"))).forEach(function(e){
        if(cellov.length>=6) return;
        var st=getComputedStyle(e);
        if(st.display==="none"||st.visibility==="hidden") return;
        if(st.position==="absolute"||st.position==="fixed") return;
        var own=""; [].forEach.call(e.childNodes,function(n){if(n.nodeType===3) own+=n.nodeValue});
        if(own.trim().length<1) return;
        var rg=document.createRange(); rg.selectNodeContents(e);
        [].slice.call(rg.getClientRects()).forEach(function(tr){
          if(tr.width<4||cellov.length>=6) return;
          var over=Math.max(tr.right-cr.right, cr.left-tr.left);
          if(over>4) cellov.push(nm(c)+"「"+own.trim().slice(0,14)+"」が列の外へ"+Math.round(over)+"px");
        });
      });
    });
    if(cellov.length) out.push("セルから文字がはみ出している: "+cellov.join(" / "));

    // ── 行頭の禁則（長音・小書き仮名・句読点・中黒が行の先頭に落ちていないか）
    //   ★ここは長く「私が画像を見る」項目だった。文字ごとの矩形を測れば機械で出せる
    //     （2026-09-11、実測で 375px に「っ」「・」の2件。目では見落としていた）。
    //   🚨 ブラウザは 。、」 の禁則は自前でやるが、中黒・小書き仮名・長音は落とす。
    //   🚨 全要素×全文字で測ると重い。自分の文字を4字以上持つ要素だけ・10件で打ち切る。
    var kin=[], KINSET="、。，．・）」』】〉ーぁぃぅぇぉっゃゅょゎヵヶァィゥェォッャュョ！？：；";
    document.querySelectorAll("p,li,h1,h2,h3,h4,dd,summary,td,th").forEach(function(e){
      if(kin.length>=10) return;
      var st=getComputedStyle(e);
      if(st.display==="none"||st.visibility==="hidden") return;
      var tn=null;
      [].forEach.call(e.childNodes,function(n){
        if(n.nodeType===3 && !tn && n.nodeValue.trim().length>3) tn=n; });
      if(!tn) return;
      var txt=tn.nodeValue, prevTop=null, rg=document.createRange();
      for(var i=0;i<txt.length;i++){
        if(!txt[i].trim()) continue;
        rg.setStart(tn,i); rg.setEnd(tn,i+1);
        var r=rg.getBoundingClientRect();
        if(r.height<1) continue;
        if(prevTop!==null && r.top>prevTop+2 && KINSET.indexOf(txt[i])>=0){
          kin.push("「"+txt[i]+"」が行頭 "+nm(e)+"（…"
            +txt.slice(Math.max(0,i-8),i+6).replace(/\s+/g," ")+"…）");
          if(kin.length>=10) break;
        }
        prevTop=r.top;
      }
    });
    if(kin.length) soft.push("行頭に落ちてはいけない字がある: "+kin.join(" / "));

    // ── 出るはずの中身が丸ごと消えていないか
    //   🚨 これが無くて実害を出した（2026-09-11）。タブの中身を差し替えるときに
    //      タブのラジオ（:checked で出す仕掛け）を外したので、資金計画の3ブロックが
    //      全部 display:none になり、節が見出しだけになった。壊れてはいないので
    //      レスポンシブも色比も改行も全部通り、リンクを渡す判断まで来てしまった。
    //   ★判定：同じ親の同じ種類の要素が【1つも見えていない】。
    //      働いているタブ・アコーディオンは必ず1つ見えているので誤検出しない。
    //      閉じたFAQ（details）は決めごとなので対象外。
    var gone=[], goneK=[], seenG={};
    document.querySelectorAll("body *").forEach(function(e){
      if(e instanceof SVGElement) return;
      if(/^(SCRIPT|STYLE|TEMPLATE|NOSCRIPT|LINK|META|TITLE|OPTION|HEAD)$/.test(e.tagName)) return;
      if(e.closest("details")||e.closest("dialog")||e.closest("[hidden]")) return;
      var s3=getComputedStyle(e);
      if(!(s3.display==="none"||s3.visibility==="hidden")) return;
      if((e.textContent||"").trim().length<20) return;
      // 🚨 追従CTAは「FVを見ている間は隠す」のが正しい作り。スクロールで出るものを
      //    「消えている」と報せると毎回赤が出る（2026-09-11、.scontact__fixed で踏んだ）。
      if(s3.position==="fixed"||s3.position==="sticky") return;
      var anc=e.parentElement, fx=false;
      for(var q=anc; q && q!==document.body; q=q.parentElement){
        var sq=getComputedStyle(q);
        if(sq.position==="fixed"||sq.position==="sticky"){ fx=true; break; }
      }
      if(fx) return;
      var par=e.parentElement; if(!par) return;
      var k=e.tagName+"."+nm(e);
      var kin=[].slice.call(par.children).filter(function(x){return x.tagName+"."+nm(x)===k});
      var anyOn=kin.some(function(x){var s4=getComputedStyle(x);
        return s4.display!=="none" && s4.visibility!=="hidden"});
      if(anyOn) return;                          // 1つでも見えていればタブ＝正常
      var gk=nm(par)+">"+k;
      if(seenG[gk]) return; seenG[gk]=1;
      if(gone.length<6){
        goneK.push(gk);
        gone.push(nm(par)+" の中の "+k+" が"+kin.length+"つとも見えていない"
          +"（「"+e.textContent.replace(/\s+/g," ").trim().slice(0,18)+"…」）");
      }
    });
    // 🚨 out に入れてはいけない。レスポンシブの出し分け（ある幅だけ隠す）は正しい作りで、
    //    375pxだけ隠れているものを事故と報せると毎回赤が出る（2026-09-11、SHARE /4 の
    //    .fcaps で踏んだ）。事故かどうかは「どの幅でも1つも見えない」で決まるので、
    //    幅をまたいで突き合わせる Python 側に判断を渡す。
    if(gone.length) soft.push("出るはずの中身が消えている: "+gone.join(" / "));

    // ── 1画面目の部品の多さ（So FB 2026-09-14「FVがごちゃごちゃしている」）
    //   地・枠・影のどれかを持つ部品を数える。suzuki-ark1 は12個・7種類で、ほかの節は1画面0〜6個だった。
    //   🚨 背景の飾り（aria-hidden）は数えない。締めの節は図形がFVより密でも散らかって見えなかった＝犯人は手前の部品。
    //   🚨 innerHeight は使えない（撮影は高さ20000pxの iframe の中）。1画面目は上から900pxとする。
    //   🚨 写真・動画・全幅の地（ヘッダーの帯・節の地）は部品に数えない。
    if(W>=1024){
      var fbBg=getComputedStyle(document.body).backgroundColor, fbN=0, fbKind={}, fbNames=[], fbTxt=0, fbBold=0, fbDeco=[], fbText=[];
      [].slice.call(document.body.querySelectorAll("*")).forEach(function(e){
        if(e.closest("svg") || /^(SCRIPT|STYLE|TEMPLATE|IMG|VIDEO|IFRAME|PICTURE|CANVAS)$/.test(e.tagName)) return;
        var r=e.getBoundingClientRect(), top=r.top+scrollY;
        if(top>=900 || r.bottom+scrollY<=0 || r.width<20 || r.height<16) return;
        var s=getComputedStyle(e);
        if(s.display==="none" || s.visibility==="hidden" || parseFloat(s.opacity)===0) return;
        if(e.closest("[aria-hidden='true']")){
          if(r.width>=40 && (s.backgroundImage!=="none" || s.backgroundColor!=="rgba(0, 0, 0, 0)")) fbDeco.push(r);
          return;
        }
        var own=[].slice.call(e.childNodes).some(function(n){return n.nodeType===3 && n.textContent.trim()});
        if(own){ fbTxt++; if(parseInt(s.fontWeight,10)>=600) fbBold++; fbText.push(r); }
        if(r.width>=W*0.9) return;
        var fill=s.backgroundColor!=="rgba(0, 0, 0, 0)" && s.backgroundColor!==fbBg;
        var line=parseFloat(s.borderTopWidth)>0 && s.borderTopStyle!=="none" && s.borderTopColor.indexOf(", 0)")<0;
        var shadow=s.boxShadow!=="none";
        if(!(fill||line||shadow)) return;
        var rad=parseFloat(s.borderTopLeftRadius)||0;
        var shape=rad>=r.height/2-1 ? (Math.abs(r.width-r.height)<2 ? "丸" : "カプセル") : (rad>0 ? "角丸" : "角");
        fbKind[[fill?"塗り":"",line?"枠":"",shadow?"影":"",shape].filter(Boolean).join("+")]=1;
        fbN++;
        if(fbNames.length<10) fbNames.push(nm(e));
      });
      var fbGap=null;
      fbText.forEach(function(a){ fbDeco.forEach(function(b){
        var dx=Math.max(0,b.left-a.right,a.left-b.right), dy=Math.max(0,b.top-a.bottom,a.top-b.bottom), g=Math.round(Math.sqrt(dx*dx+dy*dy));
        if(fbGap===null || g<fbGap) fbGap=g;
      }); });
      var fbK=Object.keys(fbKind).length;
      if(fbN>=10 || fbK>=6)
        soft.push("1画面目の部品が多い（"+W+"px）: 地・枠・影のある部品"+fbN+"個・作り"+fbK+"種類（"+fbNames.join("・")+"）"
          +"／太字"+(fbTxt?Math.round(fbBold/fbTxt*100):0)+"%"+(fbGap!==null?"／飾りの図形と文字の隙間 最小"+fbGap+"px":""));
    }

    // ── 1画面目の飾りの数と左右の偏り（So FB 2026-09-14「背景の形は少し減らしてもいいかも、バランスよく」）
    //   suzuki-ark1：見えている飾り15個、右の面積が左の1.5倍、写真の右上に4個固まっていた。
    //   🚨 飾り＝aria-hidden の中で、地か背景画像を持つ40px以上の要素。overflow で切れている分は面積に入れない
    //   🚨 左右の比は飾りが6個以上ある時だけ見る（片側に1つ置いただけの作りを偏りと報せない）
    if(W>=1024){
      // 🚨 飾りに常時アニメ（回転・上下）があると、測る瞬間で数と面積が揺れる。止めた形で測ってから戻す
      //    （suzuki-ark1：9個なのに、上がった瞬間に下端の図形が24px以上覗いて10個と数えた）
      var fdStop=document.createElement("style");
      fdStop.textContent="[aria-hidden='true'],[aria-hidden='true'] *{animation:none!important}";
      document.head.appendChild(fdStop);
      var fdN=0, fdL=0, fdR=0;
      [].slice.call(document.querySelectorAll("[aria-hidden='true'] *")).forEach(function(e){
        if(e.closest("svg")) return;
        var s=getComputedStyle(e);
        if(s.display==="none" || s.visibility==="hidden" || parseFloat(s.opacity)===0) return;
        if(s.backgroundImage==="none" && s.backgroundColor==="rgba(0, 0, 0, 0)") return;
        var r=e.getBoundingClientRect();
        if(r.width<40 || r.height<40) return;
        var L=Math.max(r.left,0), R=Math.min(r.right,W), T=r.top+scrollY, B=Math.min(r.bottom+scrollY,900);
        for(var p=e.parentElement; p && p!==document.body; p=p.parentElement){
          var ps=getComputedStyle(p);
          if(ps.overflow!=="visible" || ps.overflowY!=="visible" || ps.overflowX!=="visible"){
            var pr=p.getBoundingClientRect();
            L=Math.max(L,pr.left); R=Math.min(R,pr.right); T=Math.max(T,pr.top+scrollY); B=Math.min(B,pr.bottom+scrollY);
          }
        }
        // 🚨 見えている幅・高さが24px未満の欠片は数えない。常時揺れる図形（kv-bob の回転）が下端から14pxだけ覗き、
        //    人には図形に見えない欠片を1個と数えて赤にした（suzuki-ark1、2026-09-14）
        if(R-L<24 || B-T<24) return;
        fdN++;
        if((L+R)/2 < W/2) fdL+=(R-L)*(B-T); else fdR+=(R-L)*(B-T);
      });
      fdStop.remove();
      var fdRatio=(fdL&&fdR)?Math.max(fdL,fdR)/Math.min(fdL,fdR):null;
      // 閾値の出どころ：15個で「少し減らして」、12個で「もう少し減らして良さそう」、9個で決定（So 2026-09-14）
      if(fdN>=10 || (fdN>=6 && fdRatio!==null && fdRatio>=1.4))
        soft.push("1画面目の飾りが多いか片寄っている（"+W+"px）: 見えている飾り"+fdN+"個"
          +(fdRatio!==null?"／面積は"+(fdL>fdR?"左":"右")+"が"+(fdL>fdR?"右":"左")+"の"+fdRatio.toFixed(2)+"倍":""));
    }

    // ── 横並びの折り返しが不揃い（So FB 2026-09-14「条件3つが微妙」：1段目1個・2段目2個、右端が499/313/549とばらばら）
    //   🚨 1画面目の ul/ol で、flex の横並び・子が2〜5個のものだけ見る（タグの雲や多段のメニューを拾わないため）
    if(W>=1024){
      var fw=[];
      [].slice.call(document.querySelectorAll("ul,ol")).forEach(function(u){
        if(u.closest("[aria-hidden='true'],nav,header")) return;
        var s=getComputedStyle(u);
        if(s.display.indexOf("flex")<0 || s.flexWrap!=="wrap" || s.flexDirection.indexOf("column")===0) return;
        var r=u.getBoundingClientRect(); if(r.width<1 || r.top+scrollY>=900) return;
        var kids=[].slice.call(u.children).filter(function(c){return getComputedStyle(c).display!=="none" && c.getBoundingClientRect().width>0});
        if(kids.length<2 || kids.length>5) return;
        var tops=[], cnt=[];
        kids.forEach(function(c){
          var t=c.getBoundingClientRect().top, k=-1;
          for(var i=0;i<tops.length;i++){ if(Math.abs(tops[i]-t)<=6){ k=i; break; } }
          if(k<0){ tops.push(t); cnt.push(1); } else cnt[k]++;
        });
        if(cnt.length>1 && cnt.some(function(n){return n!==cnt[0]}))
          fw.push(nm(u)+"（"+cnt.join("個／")+"個）");
      });
      if(fw.length) soft.push("横並びが途中で折り返して段の個数がそろっていない（"+W+"px）: "+fw.join(" / "));
    }

    // ── 箱の中の大きな空き（So FB 2026-09-14 音楽レストラン「見出しと本文はいいが、その下が微妙」）
    //   隣の箱に高さを揃えて伸びた箱で、中身が上に寄って下が空く。suzuki-ark1 は「演奏編成」の箱の中身の下に209pxあった。
    //   🚨 中身の下端＝文字か画像を持つ子孫の下端の最大。padding-bottom は差し引く。角丸の無い節の地は箱に数えない
    if(W>=1024){
      var bh=[];
      [].slice.call(document.querySelectorAll("div,li,article,aside")).forEach(function(e){
        if(e.closest("[aria-hidden='true']")) return;
        var s=getComputedStyle(e), r=e.getBoundingClientRect();
        if(r.height<160 || r.width<200 || (parseFloat(s.borderTopLeftRadius)||0)<=0) return;
        var fill=s.backgroundColor!=="rgba(0, 0, 0, 0)", line=parseFloat(s.borderTopWidth)>0 && s.borderTopStyle!=="none", sh=s.boxShadow!=="none";
        if(!(fill||line||sh)) return;
        var pb=parseFloat(s.paddingBottom)||0, cb=null;
        [].slice.call(e.querySelectorAll("*")).forEach(function(c){
          var cs=getComputedStyle(c); if(cs.display==="none"||cs.visibility==="hidden") return;
          var own=[].slice.call(c.childNodes).some(function(n){return n.nodeType===3 && n.textContent.trim()});
          if(!own && ["IMG","VIDEO","IFRAME","PICTURE","CANVAS","svg","SVG"].indexOf(c.tagName)<0) return;
          var cr=c.getBoundingClientRect(); if(cr.height<1) return;
          if(cb===null || cr.bottom>cb) cb=cr.bottom;
        });
        if(cb===null) return;
        var gap=Math.round(r.bottom-pb-cb);
        // 閾値：直す対象は181px（1440）・150px（1024）。3つ並びのカードの121pxは普通の揃え方なので拾わない
        if(gap>=150 && gap>=r.height*0.35 && bh.length<4) bh.push(nm(e)+"（中身の下に"+gap+"px）");
      });
      if(bh.length) soft.push("箱の中に大きな空きがある（"+W+"px）: "+bh.join(" / "));
    }

    // ── カードの中の揃い（So FB 2026-09-14「3つの安心の高さを統一したい」）
    //   箱の高さは3枚とも367pxで同じだったが、3枚目だけ見出しが2行で、本文の書き出しが35px下がっていた。
    //   横に並ぶ同じ作りのカード（同じクラス・上端が5px以内・見出しと段落を持つ）の、最初の段落の上端を比べる
    if(W>=900){
      var ci=[], seenCi={};
      [].slice.call(document.querySelectorAll("ul,ol,div")).forEach(function(par){
        if(par.closest("[aria-hidden='true']")) return;
        var kids=[].slice.call(par.children).filter(function(k){return getComputedStyle(k).display!=="none" && k.getBoundingClientRect().width>120});
        if(kids.length<2 || kids.length>6) return;
        var cls=nm(kids[0]); if(!kids.every(function(k){return nm(k)===cls})) return;
        // 🚨 カード＝地・枠・影のある箱だけ。地の無い段組みの列（音楽レストランの左右2列）を拾って30pxと出した
        if(!kids.every(function(k){var ks=getComputedStyle(k); return ks.backgroundColor!=="rgba(0, 0, 0, 0)" || (parseFloat(ks.borderTopWidth)>0 && ks.borderTopStyle!=="none") || ks.boxShadow!=="none"})) return;
        var tops=kids.map(function(k){return k.getBoundingClientRect().top});
        if(Math.max.apply(null,tops)-Math.min.apply(null,tops)>5) return;
        var ps=kids.map(function(k){return k.querySelector("p")}), hs=kids.map(function(k){return k.querySelector("h2,h3,h4")});
        if(ps.some(function(x){return !x}) || hs.some(function(x){return !x})) return;
        var pt=ps.map(function(x){return x.getBoundingClientRect().top});
        var d=Math.round(Math.max.apply(null,pt)-Math.min.apply(null,pt));
        if(d>=8 && !seenCi[cls] && ci.length<4){ seenCi[cls]=1; ci.push(cls+"×"+kids.length+"（本文の書き出しが"+d+"pxずれる）"); }
      });
      if(ci.length) soft.push("カードの中の見出しと本文の位置がそろっていない（"+W+"px）: "+ci.join(" / "));
    }

    // ── 飾りの動きの同時数（So FB 2026-09-14「一気に動きすぎ。1個か2個ずつ。頻度も高すぎる」）
    //   1画面目の aria-hidden の飾りに付いた無限アニメを、1周を96点で止めて見て、見た目の値が変わった割合を足す。
    //   足した値＝「平均して同時に動いている数」。suzuki-ark1 の前の版は11個が常に回り＋上下に漂っていた
    //   🚨 currentTime は「遅れ込み」の時間。1周のどこかを見るには 遅れ＋経過 を入れる（遅れが負でも動く）
    if(W>=1024){
      var mvSum=0, mvN=0, mvT=[];
      document.getAnimations().forEach(function(a){
        var t=a.effect && a.effect.target; if(!t || !t.closest || !t.closest("[aria-hidden='true']")) return;
        var tm=a.effect.getTiming(); if(tm.iterations!==Infinity) return;
        var r=t.getBoundingClientRect(); if(r.top+scrollY>=900 || r.bottom+scrollY<=0 || r.width<24) return;
        var dur=typeof tm.duration==="number"?tm.duration:0; if(!dur) return;
        var cur=a.currentTime, st=a.playState, prev=null, moving=0, N=96;
        a.pause();
        for(var i=0;i<=N;i++){
          a.currentTime=(tm.delay||0)+dur*i/N;
          var cs=getComputedStyle(t), v=cs.transform+"|"+cs.rotate+"|"+cs.translate+"|"+cs.scale+"|"+cs.opacity;
          if(prev!==null && v!==prev) moving++;
          prev=v;
        }
        a.currentTime=cur; if(st==="running") a.play();
        mvSum+=moving/N; mvN++; if(mvT.indexOf(t)<0) mvT.push(t);
      });
      // 🚨 動く飾りが6個未満の作り（線や地がゆっくり流れ続ける演出。ESL・SHARE v4 は4〜5本）は数えない。
      //    指摘は「たくさんの図形が一度に動く」ことで、少数の常時の流れは意図した演出
      if(mvT.length>=6 && mvSum>2.5) soft.push("飾りが一度にたくさん動いている（"+W+"px）: 1画面目の動く飾り"+mvT.length+"個（無限アニメ"+mvN+"本）、平均して同時に"+mvSum.toFixed(1)+"個が動く");
    }

    //   緑=通過 / 赤=要対応。順は resp / orphan / br / embed / align / contrast / h2 / 消えた中身 / 禁則 / 被り / 文字の比 / 1画面目の部品 / 飾り / 折り返し / 箱の空き / カードの中の揃い / 動きの同時数。
    //   🚨 判定は必ずこの配列より【前】に置く。後ろに書くと out に積む前に色が
    //      決まるので、赤にならない（2026-09-11、消えた中身の判定で踏んだ）。
    var FLAGS=[
      out.some(function(x){return /横スクロール|画面外|切れている/.test(x)}),
      out.some(function(x){return /最終行が1〜2文字/.test(x)}),
      soft.some(function(x){return /明示改行の余り/.test(x)}),
      soft.some(function(x){return /全画面ボタン/.test(x)}),
      soft.some(function(x){return /高さ・位置がそろっていない/.test(x)}),
      soft.some(function(x){return /地との差が小さくて/.test(x)}),
      soft.some(function(x){return /節見出しが節ごとに違う/.test(x)}),
      soft.some(function(x){return /出るはずの中身が消えている/.test(x)}),
      soft.some(function(x){return /行頭に落ちてはいけない字/.test(x)}),
      out.some(function(x){return /文字が写真に被っている/.test(x)}),
      out.some(function(x){return /文字が地に沈んで読めない/.test(x)}),
      soft.some(function(x){return /1画面目の部品が多い/.test(x)}),
      soft.some(function(x){return /1画面目の飾りが多いか片寄っている/.test(x)}),
      soft.some(function(x){return /横並びが途中で折り返して/.test(x)}),
      soft.some(function(x){return /箱の中に大きな空きがある/.test(x)}),
      soft.some(function(x){return /カードの中の見出しと本文の位置がそろっていない/.test(x)}),
      soft.some(function(x){return /飾りが一度にたくさん動いている/.test(x)}),
      out.some(function(x){return /セルから文字がはみ出している/.test(x)}),
      out.some(function(x){return /両端揃えで字間が広がっている/.test(x)}),
    ];
    var fl=document.createElement("div");
    fl.style.cssText="position:absolute;left:0;top:0;z-index:2147483647;display:flex";
    FLAGS.forEach(function(bad){
      var s=document.createElement("i");
      s.style.cssText="width:16px;height:16px;display:block;background:"+(bad?"#e00000":"#00a000");
      fl.appendChild(s);
    });
    document.body.appendChild(fl);


    // ── 我々の決めごと（rules.json）。壊れているかではなく「決めたとおりか」。
    //   🚨 品質チェックとは別の層にする。混ぜると「欠陥ではないのに赤」になり、
    //      赤を見なくなる。FB52件の半分（24件）が仕様の指示だったので必要になった。
    //   🚨 実測で書く。「FAQにアニメを入れる」のような挙動はソース側（Python）で見る。
    var rules=[];
    function rule(id, ok, note){ rules.push({id:id, ok:!!ok, note:note||"", w:W}); }

    var det=document.querySelectorAll("details");
    if(det.length){
      var opened=[].slice.call(det).filter(function(e){return e.open});
      rule("faq-closed", opened.length===0,
           opened.length ? opened.length+"問が開いた状態で始まる（"
             +(opened[0].textContent.replace(/\s+/g," ").trim().slice(0,16))+"…）" : "");
    }

    // FV＝h1 を含む器。🚨 最初の <section> 決め打ちは当たらない。E型の1節目は
    //    「設計相談会」の帯で、FVはその次だった（2026-09-11）。#fv → h1の親 → 先頭 の順。
    var h1e=document.querySelector("h1");
    var fv=document.getElementById("fv") || (h1e && h1e.closest("section,header"))
           || document.querySelector("section") || document.body;
    var fvImgs=[].slice.call(fv.querySelectorAll("img,picture,video")).filter(function(e){
      var s2=getComputedStyle(e); if(s2.display==="none"||s2.visibility==="hidden") return false;
      var r2=e.getBoundingClientRect(); return r2.width>=120 && r2.height>=80;
    });
    if(fvImgs.length){
      // B2Cは2枚まで（So 2026-09-14。ESL club は小学生と中高生の2枚でクライアントに通っている）。
      // ページが B2C かは <meta name="lp-audience" content="b2c"> で申告する（テンプレのB2C版は build.py が入れる）
      var aud=((document.querySelector('meta[name="lp-audience"]')||{}).content||"").toLowerCase();
      var fvMax = aud==="b2c" ? 2 : 1;
      rule("fv-one-photo", fvImgs.length<=fvMax,
           fvImgs.length>fvMax ? "FVに幅120px以上の写真が"+fvImgs.length+"枚ある"+(fvMax>1?"（B2Cは"+fvMax+"枚まで）":"") : "");
      // スマホ（375〜900px）は写真がCTAより上
      if(W<=900){
        var cta=[].slice.call(fv.querySelectorAll("a,button")).filter(function(e){
          var r2=e.getBoundingClientRect(); return r2.width>=90 && r2.height>=34;
        });
        if(cta.length){
          var pt=Math.min.apply(null,fvImgs.map(function(e){return e.getBoundingClientRect().top}));
          var ct=Math.min.apply(null,cta.map(function(e){return e.getBoundingClientRect().top}));
          rule("mobile-fv-photo-above-cta", pt<ct,
               pt<ct ? "" : "写真の上端"+Math.round(pt)+"px がCTAの上端"+Math.round(ct)+"px より下");
        }
      }
    }

    var h1=h1e || fv.querySelector("h1");
    if(h1){
      // 🚨 「色が違うか」だけで見てはいけない。地が濃い雰囲気（元気）では見出しが白で、
      //    強調は下線（box-shadow の inset）で付けてある。色比較だけだと
      //    「強調が無い」と誤判定する（2026-09-11、fv/01_genki で踏んだ）。
      //    元のFBは「どこかを目立たせる」なので、下線・地色・枠も強調として数える。
      var base=getComputedStyle(h1).color, acc=0, how=[];
      h1.querySelectorAll("span,em,strong,b,mark").forEach(function(e){
        if(!e.textContent.trim()) return;
        var s5=getComputedStyle(e);
        if(s5.color!==base){ acc++; how.push("色"); return; }
        if(s5.boxShadow!=="none"){ acc++; how.push("下線"); return; }
        // 🚨 蛍光ペン風のマーカーは background-image（linear-gradient）で引く。
        //    backgroundColor だけ見ると透明なので「強調が無い」と誤判定する
        //    （2026-09-13、ピースグリーンの文字が2.55で読めずマーカーに変えたときに踏んだ）。
        if(s5.backgroundImage && s5.backgroundImage!=="none"){ acc++; how.push("マーカー"); return; }
        var bgc=s5.backgroundColor;
        if(bgc && bgc!=="rgba(0, 0, 0, 0)" && !/, 0\)$/.test(bgc)){ acc++; how.push("地色"); return; }
        if(parseFloat(s5.borderBottomWidth)>=1){ acc++; how.push("枠"); return; }
        if(s5.textDecorationLine!=="none"){ acc++; how.push("下線"); }
      });
      rule("h1-accent", acc>0, acc ? "" : "FV見出しに強調が1つも無い（色・下線・地色・枠のいずれも）");
    }

    // ── LPの基本の作り（So FB 2026-09-14「初歩的なヘッダー固定、アニメーションとかはやってよ 他にもあると思うけど」）
    //   🚨 言われるまで入っていなかった。品質チェックは「壊れていないか」しか見ないので、
    //      作りが素朴なまま全項目を通ってリンクを渡していた。
    function fixedAnc(e){
      for(var q=e; q && q!==document.body && q!==document.documentElement; q=q.parentElement){
        var ps=getComputedStyle(q).position;
        if(ps==="fixed"||ps==="sticky") return q;
      }
      return null;
    }
    var hdEl=document.querySelector("body > header") || document.querySelector("header");
    if(hdEl){
      var hfx=fixedAnc(hdEl);
      rule("header-fixed", !!hfx,
           hfx ? "" : "ヘッダーがスクロールで流れて消える（header にも親にも position:fixed / sticky が無い）");
    }
    if(W<=900){
      // 画面に残るCTA。ヘッダー・ナビの中のボタンと、全画面のメニュー（高さが画面の半分超）は数えない。
      // 🚨 FVの間は隠すのが正しい作り（visibility:hidden）なので、見えているかでは判定しない
      var stick=[].slice.call(document.querySelectorAll("a[href],button")).filter(function(a){
        if(a.closest("header")||a.closest("nav")) return false;
        var q=fixedAnc(a); if(!q) return false;
        return q.getBoundingClientRect().height < innerHeight*0.5 && q.getBoundingClientRect().height < 200;
      });
      rule("mobile-sticky-cta", stick.length>0,
           stick.length ? "" : "スマホで画面に残るCTAが無い（ヘッダーの外に position:fixed / sticky のボタンが無い）");
    }
    var d=document.createElement("div");
    d.id="__chk";
    // 🚨 out だけを載せていたので、soft（見立て）に入れた検出が画像の外に出せず、
    //    _check.json は「5幅のいずれかで検出」しか持てなかった。
    //    チェックリスト自身の決めごと（どこ・何が・どう直すかを書く）に反していた。
    d.setAttribute("data-result", JSON.stringify({out:out, soft:soft, rules:rules, gone:goneK}));
    // 🚨 狭い幅（375/600px）は iframe に入れないと実幅で組まれない（Chromeの窓は
    //    500px未満にできない）。だが --dump-dom は iframe の load を待たないので、
    //    親から子を読むと必ず空になる。→ 子から親へ書き上げる。
    try{ if(window.parent!==window)
      window.parent.document.body.setAttribute("data-result",
        JSON.stringify({out:out, soft:soft, rules:rules, gone:goneK})); }catch(e){}
    d.style.cssText="position:absolute;left:0;top:16px;z-index:2147483646;background:"+
      (out.length?"#c00":"#063")+";color:#fff;font:12px/1.5 monospace;padding:6px;max-width:100%;white-space:pre-wrap";
    d.textContent=(out.length? "NG " : "OK ")+W+"px\\n"+out.concat(
      soft.map(function(x){return "［見立て］"+x})).join("\\n");
    document.body.appendChild(d);
  },2600);
});
</script>"""
    open(tmp, "w", encoding="utf-8").write(h.replace("</body>", probe + "\n</body>"))


def detail_gone_msg(detail, keys):
    """どの幅でも消えていたグループについて、probe が書いた説明文を拾う。"""
    parts = []
    for m in (detail.get("soft") or []):
        if "出るはずの中身が消えている" not in m:
            continue
        for seg in m.split("出るはずの中身が消えている: ")[-1].split(" / "):
            for k in keys:
                par, _, kind = k.partition(">")
                if par in seg and kind.split(".")[-1] in seg and seg not in parts:
                    parts.append(seg)
    return ("出るはずの中身が消えている（どの幅でも1つも見えない）: "
            + (" / ".join(parts) if parts else " / ".join(sorted(keys))))[:900]

def house_rules(src_html, probe_rules):
    """我々の決めごと（rules.json）の判定をまとめる。

    ★品質チェックと分ける理由（2026-09-11）
      台帳のFB52件を種別に分けたら半分（24件）が「こうしてほしい」という仕様の指示で、
      品質チェックでは1件も防げなかった。しかも同じ指摘が案件をまたいで繰り返し来る。
      → 一度言われたら決めごとにして、次からは機械が見る。これが学習の実体。
    ★欠陥ではないのでリンクは止めない。外すときは理由を書いて外す。
    """
    rf = os.path.join(os.path.dirname(os.path.abspath(__file__)), "rules.json")
    if not os.path.exists(rf):
        return []
    defs = json.load(open(rf, encoding="utf-8")).get("rules", [])
    s = open(src_html, encoding="utf-8").read()
    # 🚨 HTMLコメントだけ落としても足りない。CSSの /* … */ に「外した」経緯を
    #    書いてあると、その文言を本文だと誤って拾う（2026-09-11に踏んだ）。
    body = re.sub(r"<!--.*?-->", "", s, flags=re.S)
    body = re.sub(r"/\*.*?\*/", "", body, flags=re.S)

    src_judge = {}
    # FAQの開閉アニメ。挙動なので座標では出ない。details を animate している箇所を見る
    if "<details" in body:
        js = " ".join(re.findall(r"<script[^>]*>(.*?)</script>", body, re.S))
        src_judge["faq-anim"] = (
            bool(re.search(r"\.animate\(", js)) and "details" in js,
            "" if re.search(r"\.animate\(", js) else "details の開閉が既定のまま（瞬間的に開く）",
        )
    # スクロールで順に出す（So FB 2026-09-14「初歩的な…アニメーションとかはやってよ」）。
    # 挙動なので座標では見えない。監視（IntersectionObserver）と、出す対象の印（.fx / data-rv）を見る
    js_all = " ".join(re.findall(r"<script[^>]*>(.*?)</script>", body, re.S))
    n_fx = len(re.findall(r'class="[^"]*\bfx\b', body)) + len(re.findall(r"\bdata-rv\b", body))
    has_io = "IntersectionObserver" in js_all
    ok_motion = has_io and (n_fx >= 6 or "data-rv" in js_all)
    src_judge["scroll-motion"] = (
        ok_motion,
        "" if ok_motion else ("スクロールで出る演出が無い（IntersectionObserver が無い）" if not has_io
                              else f"出す対象（.fx / data-rv）が{n_fx}個しか無い"),
    )
    # 開いたらいちばん上から（So FB 2026-09-14「ARK Hills Music Week 2026｜音の遊び場 開いたときにこれが見えない」）。
    # 少し下げて再読み込みすると、ブラウザが前のスクロール位置（44px）を戻し、FVの一行目が固定ヘッダーの裏に隠れた。
    # 撮影は必ず最上部から始まるので座標では出ない。挙動なのでソースで見る
    has_manual = bool(re.search(r"scrollRestoration\s*=\s*['\"]manual['\"]", js_all))
    src_judge["open-at-top"] = (
        has_manual,
        "" if has_manual else "history.scrollRestoration='manual' が無い（再読み込みで途中から始まり、FVの上端が固定ヘッダーの裏に隠れる）",
    )
    # フォームの定型注記
    if "<form" in body or "ご記入" in body:
        hit = re.search(r"ご記入いただいた内容は[^<]{0,40}", body)
        src_judge["no-boilerplate-note"] = (
            not hit, ("「" + hit.group(0)[:26] + "…」が残っている") if hit else "")

    # probe の結果は幅ごとに来る。1つでも破っていれば破り
    by_id = {}
    for r in probe_rules or []:
        k = r.get("id")
        if not k:
            continue
        cur = by_id.get(k)
        note = (f"［{r.get('w')}px］" + r["note"]) if r.get("note") else ""
        if cur is None or (cur[0] and not r.get("ok")):
            by_id[k] = (bool(r.get("ok")), note)
        elif not cur[0] and note and note not in cur[1]:
            by_id[k] = (cur[0], (cur[1] + " / " + note)[:300])

    out = []
    for d in defs:
        k = d["id"]
        j = by_id.get(k, src_judge.get(k))
        if j is None:
            out.append({**d, "state": "skip", "note": "この型では判定の対象が無い"})
        else:
            out.append({**d, "state": "ok" if j[0] else "ng", "note": j[1]})
    return out


def flat(png, w):
    """撮影が失敗して単色で塗り潰された画像になっていないか。

    🚨 3回作り直している。判定を「行の単色率」で書くと、余白の多いページを
       失敗と誤判定する：
       ① 元は y=600〜9000 を一律に見ていた → 短いページ（5節）が全滅
       ② 中身の下端までに直したが「7割以上の行が1〜2色なら失敗」にした
          → 1440px の余白の広いページで20/28行が白く、また誤判定（2026-09-11）
       この関数の役目は「撮影が失敗したか」だけ。失敗した画像は"全体で"色が
       ほぼ無い。だから行ごとに数えず、画像全体の色数で見る。
    """
    im = Image.open(png).convert("RGB")
    px = im.load()
    W, H = im.size
    xs = range(3, min(w, W) - 3, max(1, min(w, W) // 40))
    # 中身の下端。下から粗く上がって、地と違う画素が出たところ
    bottom = 0
    for y in range(H - 1, 0, -40):
        if len({px[x, y] for x in xs}) > 2:
            bottom = y
            break
    if bottom < 200:
        return True                      # 本当に何も写っていない
    ys = range(20, bottom, max(1, bottom // 60))
    colors = {px[x, y] for y in ys for x in xs}
    # 失敗した画像は全体で1〜3色。文字が1行でも写っていれば数十色になる
    return len(colors) <= 3

def shoot(page, out, w, h=20000):
    """iframe に入れて実幅で撮る（Chrome のウィンドウは500px未満にできないため）。"""
    d = os.path.dirname(out)
    wrap = os.path.join(d, f"_w{w}.html")
    open(wrap, "w", encoding="utf-8").write(
        f'<body style="margin:0;background:#bbb">'
        f'<iframe src="file://{page}" style="width:{w}px;height:{h}px;border:0;display:block"></iframe></body>')
    for _ in range(3):
        subprocess.run([sys.executable, SHOT, wrap, out, "--size", f"{w+30}x{h}", "--wait", "17000"],
                       capture_output=True)
        if os.path.exists(out) and not flat(out, w):
            return True
    return False


# ── どう直すか。項目名だけ出されても何をすればいいか分からない（Soの指摘）ので、
#    機械の項目にも手当てを1行ずつ持たせる。
HOW = {
    "responsive": "その要素の width/min-width を外すか、親に overflow-x:auto の器を付ける。"
                  "表なら器に入れて中でスクロールさせる",
    "orphan-line": "word-break:keep-all を当て、意味の切れ目に <wbr> を入れる。"
                   "keep-all だけだと溢れるので <wbr> は必須",
    "br-margin": "<br> の位置を1つ手前の意味の切れ目へ動かす。"
                 "器に対して1割の余りが出るまで動かす（実機Safariは字が数%広い）",
    "embed-controls": "iframe の幅を280px以上にし、allow に fullscreen を入れる",
    "alignment": "その親を flex/grid にして align-items:stretch にするか、"
                 "揃えたい子に min-height を入れて行数の差を吸収する。"
                 "★棒グラフのように高さの差が意味を持つ並びは直さない",
    "contrast": "罫なら色を1段濃くする（例 #e1e5ec → #c2d0e0）。見せる必要が無ければ消す。"
                "面（ボタン）なら塗りを地から離す色にする。地が緑ならボタンは緑を避ける",
    "text-contrast": "文字色をブランドの明るい色から外す。明るい主役色は面（ボタン・帯・マーカー）に使い、"
                     "文字の強調は白地で4.5を超える色（補色など）か墨にする",
    "letter-spread": "その行が短いまま両端に伸ばされている。原因はたいてい、後ろの語を nb（inline-block）で"
    "囲んで次の行へ送っていること。nb を外し、孤立行は段落の max-width を1〜2字ぶん詰めて直す。"
    "1文だけの段落は両端揃えをやめて中央か左に寄せる。",
    "cell-overflow": "そのセルの white-space:nowrap を外し（word-break:keep-all と <wbr> で文節で折る）、"
    "中の札・補足は display:flex などで行を分ける。列幅を変えるより、はみ出している中身を折る。",
    "overlap": "文字の器の幅を写真の手前で止める（width を 100% 以下に・min-width:0）。"
               "意図して写真の上に字を置くなら、写真を position:absolute の背景にして"
               "文字との比を測る",
    "kinsoku": "その語の前で折れないように <span class=\"nb\"> で囲む。"
               "中黒で始まる語（・見積 など）は語のまとまりごと nowrap にする。"
               "長音・小書き仮名は前の字とセットで囲む",
    "content-gone": "その要素を出す仕掛け（タブのラジオ、:checked、JSのクラス付与）が"
                    "外れていないか見る。タブを使わないなら display:block の変種クラスを当てる",
    "h2-uniform": "節ごとに書いている見出しの級数をトークンに寄せる"
                  "（--h2 / --h2-w / --h2-lh / --h2-ls）。節の部品側では指定しない",
    "fv-busy": "帯・丸枠・タグの中の文字は、枠と地を外して地の上にじかに置く。"
               "まとまりは余白の差で作る（まとまりの中は狭く、まとまりの間は広く）。"
               "枠を残すのはボタンと写真だけにし、手前の色はボタンの1色に絞る（飾りの図形と同じ色を手前で使わない）",
    "fv-deco": "重い側から、固まっている所（写真の角・見出しの横など3個以上寄っている所）の飾りを外す。"
               "並びの規則（1つおき・等間隔）が残る外し方にし、位置は動かさない",
    "fv-wrap": "並べる器を広げて1段に収める（見出しの列から出して上の段に通すなど）。"
               "収まらない幅では縦に1個ずつ積む（1個／2個のような半端な段を作らない）",
    "box-hole": "隣の箱に高さを揃えるのをやめて（align-items:start）箱を中身の高さに戻すか、"
                "中身の少ない箱を別の列へ移して列ごとの下端で揃える。空きを文字で埋めない",
    "card-inner": "見出しの欄を一番行数の多いカードに合わせた高さにそろえる（min-height: 行数×行送り、1行の見出しは欄の中で上下中央）。"
                  "見出しの字数を減らして行数をそろえるのは原稿を変えるので最後の手段",
    "motion-calm": "飾りを全部同時に動かさない。まとまりの中で順番を振り（--i）、1つずつ間を空けて動かす（例：8秒おきに1個・動くのは1.4秒）。"
                   "常に揺らす・漂わせる動きは全部に付けない",
}


def dump_detail(page, w=1440):
    """probe が書いた検出の中身（data-result）を取り出す。

    🚨 画素のマーカーは「赤か緑か」しか運べない。どこの何が何pxずれているかは
       DOM の data-result にしか無い。撮影とは別に読む。
    🚨 Chrome のウィンドウは500px未満にできない。--window-size=375 で開くと
       黙って500pxで組まれ、狭い幅の計測が全部嘘になる（2026-09-11に踏んだ：
       375pxで出るはずの「揃い」が出ず、出た「改行の余裕」は実は500pxの値）。
       → 撮影と同じく iframe に実幅で入れ、中の data-result を親へ写して読む。
    """
    import html as _h
    d = os.path.dirname(os.path.abspath(page))
    wrap = os.path.join(d, f"_dom{w}.html")
    open(wrap, "w", encoding="utf-8").write(
        '<body style="margin:0">'
        f'<iframe id="f" src="file://{os.path.abspath(page)}" '
        f'style="width:{w}px;height:20000px;border:0;display:block"></iframe>'
        '<script>setTimeout(function(){try{'
        'var b=document.getElementById("f").contentDocument.querySelector("[data-result]");'
        'if(b)document.body.setAttribute("data-result",b.getAttribute("data-result"));'
        '}catch(e){document.body.setAttribute("data-err",String(e))}},12000)<\/script></body>')
    try:
        r = subprocess.run([CHROME, "--headless", "--disable-gpu",
                            "--allow-file-access-from-files",
                            f"--window-size={max(w,520)+30},9000",
                            "--virtual-time-budget=17000",
                            "--dump-dom", "file://" + wrap],
                           capture_output=True, text=True, errors="ignore")
    finally:
        if os.path.exists(wrap):
            os.remove(wrap)
    m = re.search(r'data-result="([^"]*)"', r.stdout or "")
    if not m:
        return {"out": [], "soft": [], "rules": [], "gone": []}
    try:
        dd = json.loads(_h.unescape(m.group(1)))
        return dd if isinstance(dd, dict) else {"out": dd, "soft": [], "rules": [], "gone": []}
    except Exception:
        return {"out": [], "soft": [], "rules": [], "gone": []}

def read_flags(png):
    """左上に並べた16pxの色マーカーを読む。
    順は resp / orphan / br-margin / embed / alignment / contrast / h2-uniform /
    content-gone（probe の FLAGS と同じ8本）。"""
    px = Image.open(png).convert("RGB").load()
    out = []
    for i in range(19):
        c = px[i * 16 + 8, 8]
        out.append("ng" if (c[0] > 150 and c[1] < 90) else ("ok" if (c[1] > 110 and c[0] < 90) else "?"))
    return out


def read_badge(png, w):
    """左上に描かせた判定バッジを読む。赤(#c00)ならNG、緑(#063)ならOK。"""
    px = Image.open(png).convert("RGB").load()
    hits = [px[x, y] for y in range(18, 56, 4) for x in range(2, min(60, w), 4)]
    ng = sum(1 for c in hits if c[0] > 150 and c[1] < 80 and c[2] < 80)
    ok = sum(1 for c in hits if c[0] < 60 and 80 < c[1] < 150 and c[2] < 90)
    return "NG" if ng > ok else ("OK" if ok else "?")


# ══════════════════════════════════════════════════════════════════
#  チェックリスト（checklist.json）に沿った判定
#  ここが「学習するシステム」の本体。指摘が来たら項目を足す。
# ══════════════════════════════════════════════════════════════════
ROOT = os.path.dirname(os.path.abspath(__file__))


def _reg():
    try:
        return json.load(open(os.path.join(ROOT, "lp-registry.json"), encoding="utf-8"))
    except Exception:
        return {"projects": []}


def find_version(vid):
    """版idから、その案件と版の記録を引く。"""
    for p in _reg().get("projects", []):
        for v in p.get("versions", []):
            if v["id"] == vid:
                return p, v
    return None, None


def plain(html):
    """タグを落として本文だけにする。突き合わせ用。"""
    h = re.sub(r"(?is)<(script|style|svg)[^>]*>.*?</\1>", " ", html)
    h = re.sub(r"(?s)<!--.*?-->", " ", h)
    h = re.sub(r"<[^>]+>", "\n", h)
    h = h.replace("&nbsp;", " ").replace("&amp;", "&").replace("&#39;", "'")
    return [x.strip() for x in h.split("\n") if x.strip()]


def check_wording(lines):
    """表記ゆれ。過去FBで3回指摘された。"""
    bad = []
    for w in ("お子様", "保護者様", "生徒様"):
        n = sum(l.count(w) for l in lines)
        if n:
            bad.append(f"{w} ×{n}")
    return ("ng", " / ".join(bad)) if bad else ("ok", "「さま」に統一されている")


def check_script(lines, sp):
    """原稿との突き合わせ。原稿にあってLPに無い文を出す。"""
    if not sp or not os.path.exists(sp):
        return ("skip", "原稿が未登録（lpv.py script <案件> --new）")
    raw = open(sp, encoding="utf-8").read()
    raw = raw.split("## v1 からの変更")[0].split("## v2 からの変更")[0]
    # ★原稿の後ろの「制作メモ」「【要確認】一覧」は作り手への申し送りで、LPに出る文ではない
    #   （suzuki-ark v1 で8件がそのまま「LPに無い」と出た）
    raw = re.split(r"\n#+\s*(?:制作メモ|【要確認】)", raw)[0]
    src = [x.strip() for x in raw.split("\n")]
    # ★Googleドキュメントの構成案（netrex-analog v1 2026-12-01）は、行頭の役割ラベル（見出し案・説明文案…）が
    #   本文と区切り無しでつながる（「説明文案FAXで届く…」）。ラベルを外さないと、先頭22字が一致せず全部「LPに無い」になる。
    #   同じ書式の原稿には、作り方の指示（「掲載要素」「料金の見せ方」の下の行・「見せ方…」・［画像:…］・canonical等の設定の※行・URL）
    #   も混ざるので、その書式の原稿のときだけ対象から外す。※で始まるLPの注記（※個人差があります 等）は外さない
    ROLE = r"^(?:見出し案|説明文案|タイトル案|補足文案|締めの一文案|最後のCTA案)"
    if any(re.match(ROLE, x) for x in src):
        # ★Googleドキュメントの行内改行（Shift+Enter）は \x0b で残る。「見出し案\x0b本文」「課題①：題\x0b本文」「・項目\x0b・項目」を行に分ける
        src = [y.strip() for x in src for y in x.split("\x0b")]
        keep, skip = [], False
        for s in src:
            if s in ("掲載要素", "料金の見せ方", "見せ方"):
                skip = True
                continue
            if skip:
                if not s or s.startswith("◆") or re.match(ROLE, s):
                    skip = False
                else:
                    continue
            if (s.startswith(("[画像", "見せ方")) or re.match(r"^https?://\S+$", s)
                    or (s.startswith("※") and re.search(r"設定|canonical|タグ", s))):
                continue
            keep.append(re.sub(ROLE, "", s))
        src = keep
    body = "".join(lines)
    nb = re.sub(r"[\s　]", "", body)
    # →＝「流れ：A → B → C」の手順の区切り。「。」でも切って文ごとに見る（suzuki-ark の演奏編成「A＋B／…／A＋B。同じ曲でも…」を
    #   札に分けて並べたら、区切り記号を隠し文字で残さないと「チェロ。同じ」がつながらず落ちた。隠し文字はコピーすると混ざる）
    SEP = r"[｜|／/　→。]"
    miss = []
    for s in src:
        if s.startswith("# "):         # 文書の題（「── LP原稿 v1」）
            continue
        s = re.sub(r"^[-#\s*]+", "", s).strip()
        # ★［〜を配置］は素材の置き場所の指示。LPには出ない（glassy-z v1 2026-11-17）
        if re.match(r"^［[^］]*］$", s):
            continue
        # ★行頭の「・」は箇条書きの記号。LPでは ul の li になって付かない（glassy-z v1）
        s = re.sub(r"^・\s*", "", s)
        # ★見出し・ラベル・注記は「LPにそのまま出る文」ではないので対象外
        if len(s) < 20 or s.startswith(("（", "注記", "見出し", "受領", "反映先", "現状のLP")):
            continue
        label = ""
        if "：" in s[:14]:              # 「補助コピー：」「ボタン：」など（「カテゴリー・ハッシュタグ：」12字＝glassy-z）
            label, s = s.split("：", 1)
            s = s.strip()
        if s.startswith("ESL club オンライン校") and "原稿" in s:
            continue
        # ★【】は原稿の書き手への指示・要確認（【要確認】【確認先】【公式サイトから転記】）。LPには出ない
        # ★枠は「｜」に置き換えて区切りにする。消すだけだと「当日の実施状況は【確認先】でご確認ください」が
        #   「…状況はでご確認ください」とつながり、文ごとに見る時に落ちた（2026-09-14）
        s = re.sub(r"【[^】]*】", "｜", s)
        # ★（主CTA）（ページ内リンク）（外部リンク・参考導線）（アイコン付きで横並び…）も指示。
        #   「〜ページへリンク」の「リンク」も同じ。LPの（土）（8曲）のような括弧は残す
        s = re.sub(r"（[^）]*(?:CTA|リンク|導線|ページ内|位置|並び|アイコン|転記)[^）]*）", "", s)
        if re.search(r"CTA|ボタン", label):
            s = re.sub(r"へリンク$", "へ", s)
        # ★「1. 」「Q．」の番号・記号はLPでは付かない（番号は CSS の counter で出すことが多い）
        # ★行頭の丸数字（①予約・申込不要）も同じ。LPでは CSS の連番になる（suzuki-ark v2 で ②③ を誤検出）
        s = re.sub(r"^(?:\d+[.．]|[①-⑳])\s*", "", s)
        faq = bool(re.match(r"^Q[．.]", s))
        s = re.sub(r"^[QA][．.]\s*", "", s)
        if len(s) < 20:
            continue
        # ★原稿の「POINT1　見出し｜リード」は、LPでは別々の要素に分かれる。
        #   区切って、それぞれがLPにあるかを見る。
        segs = re.split(SEP, s)
        parts = [x for x in segs if len(re.sub(r"[\s　]", "", x)) >= 12]
        # ★Q&A の問いは短い（「参加費はかかりますか」10字）。問いだけは6字から見る
        if faq and segs and 6 <= len(re.sub(r"[\s　]", "", segs[0])) < 12:
            parts.insert(0, segs[0])
        # ★区切って全部が短い行（表の見出し行「| 日時 | 内容 |」、ボタン名の並び）は文ではない
        if not parts and re.search(SEP, s):
            continue
        parts = parts or [s]
        for q in parts:
            core = re.sub(r"[\s　]", "", re.sub(r"^POINT\d+", "", q))
            if core[:22] and core[:22] not in nb:
                miss.append(q.strip()[:36])
    if miss:
        return ("ng", f"原稿にあってLPに無い: " + " / ".join(miss[:4]))
    return ("ok", f"原稿（{os.path.basename(sp)}）の文はすべてLPにある")


def check_self(html):
    """ページ内の不一致。POINT の一覧と詳細で見出しが違わないか。"""
    li = re.findall(r'<li class="fnc__item.*?</li>', html, re.S)
    ti = re.findall(r'<h3 class="vhr__title">(.*?)</h3>', html, re.S)
    if not li or not ti:
        return ("skip", "対象の型ではない")
    bad = []
    dets = [re.sub(r"<[^>]+>", "", b).strip() for b in ti]
    # ★位置で組にしない。一覧の1つを外すと（esl-col3 で特徴01を外した）以降が全部ずれて誤検出する。一覧の見出しが詳細のどれかと一致するかで見る
    for i, a in enumerate(li, 1):
        # ★文中の飾り・改行止め（span/wbr/em など）で見出しを分けない。「保護者さまが<span class=nb>忙しくても安心</span>」を
        #   「保護者さまが」だけと読んで不一致にしていた（esl-col3、2026-11-19）
        a = re.sub(r"<svg\b.*?</svg>", "", a, flags=re.S)   # ★アイコンの中の文字（「A」「あ」）は見出しではない（esl-col3、2026-11-19）
        a = re.sub(r"</?(?:span|wbr|em|strong|b|i|small|br)\b[^>]*>", "", a)
        at = [x.strip() for x in re.sub(r"<[^>]+>", "\n", a).split("\n") if x.strip()]
        at = [x for x in at if not re.fullmatch(r"0?\d+", x)]   # 「01」などの番号は見出しではない
        head = at[0] if at else ""
        if head and head not in dets:
            near = dets[i - 1] if i - 1 < len(dets) else ""
            bad.append(f"POINT{i}: 一覧「{head}」/ 詳細「{near}」")
    return ("ng", " / ".join(bad)) if bad else ("ok", f"一覧と詳細の見出しが一致（{len(ti)}件）")


def check_nesting(html):
    """HTMLの入れ子の崩れ。閉じタグが1つ余ると、その後ろの節が中央の枠（.wrap）の外に出て左端に寄る。
    ★Satu Inbox（2026-11-19）：文を差し替えたときに </div> が1つ余り、解決の節の後半2段が画面の左端に張り付いた。
      横スクロールも出ず、見た目のずれなので他の項目では捕まらなかった"""
    from html.parser import HTMLParser
    void = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr", "param"}

    class P(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True); self.st = []; self.err = []; self.svg = 0
        def handle_starttag(self, t, a):
            if t == "svg": self.svg += 1
            if self.svg or t in void: return
            self.st.append((t, self.getpos()[0]))
        def handle_endtag(self, t):
            if t == "svg": self.svg = max(0, self.svg - 1); return
            if self.svg or t in void: return
            if self.st and self.st[-1][0] == t: self.st.pop(); return
            names = [x[0] for x in self.st]
            if t in names:
                while self.st and self.st[-1][0] != t:
                    x = self.st.pop()
                    if x[0] not in ("p", "li", "dt", "dd", "option", "tr", "td", "th"): self.err.append(f"<{x[0]}>（{x[1]}行）の閉じ忘れ")
                self.st.pop()
            else:
                self.err.append(f"</{t}>（{self.getpos()[0]}行）が余っている")
    body = re.sub(r"(?is)<(script|style)\b.*?</\1>", "", html)
    pr = P(); pr.feed(body)
    left = [f"<{x[0]}>（{x[1]}行）" for x in pr.st if x[0] not in ("html", "body", "head", "p", "li")]
    bad = pr.err + ([f"閉じていない：{'、'.join(left[:3])}"] if left else [])
    return ("ng", " / ".join(bad[:4])) if bad else ("ok", "開きタグと閉じタグが全部対応している")


def check_links(html, base):
    """画像の実在と YouTube の再生可否。"""
    miss = []
    for u in set(re.findall(r'(?:src|href)="((?!http|#|mailto:|tel:|data:|/)[^"]+)"', html)):
        u = u.split("?")[0]
        if u.endswith((".html", "/")) or not os.path.splitext(u)[1]:
            continue
        if not os.path.isfile(os.path.join(base, u)):
            miss.append(u)
    dead = []
    for yid in set(re.findall(r'data-yt="([^"]+)"', html)):
        try:
            r = subprocess.run(["curl", "-s", "-o", "/dev/null", "-w", "%{http_code}",
                                f"https://www.youtube.com/oembed?url=https://youtu.be/{yid}&format=json"],
                               capture_output=True, text=True, timeout=20)
            if r.stdout.strip() != "200":
                dead.append(f"{yid}({r.stdout.strip()})")
        except Exception:
            dead.append(f"{yid}(確認できず)")
    msg = []
    if miss: msg.append("見つからないファイル: " + " / ".join(miss[:4]))
    if dead: msg.append("再生できない動画: " + " / ".join(dead))
    return ("ng", " ／ ".join(msg)) if msg else ("ok", "画像・動画とも生きている")


def check_lineage(vid):
    """先祖返り。派生元が、その案件で一番あとにFBを反映した版か。"""
    p, v = find_version(vid)
    if not p or not v or not v.get("parent"):
        return ("skip", "派生元が無い（初版）")
    ids = [x["id"] for x in p["versions"]]
    par = v["parent"]
    later = [x for x in p["versions"]
             if x.get("fb") and x["id"] != vid and ids.index(x["id"]) > ids.index(par)] if par in ids else []
    if later:
        return ("ng", f"派生元 {par} より後に FB を持つ版がある: " + ", ".join(x["id"] for x in later))
    return ("ok", f"派生元 {par} は最新のFB反映版")


def check_publish(html):
    """公開前の設定。noindex の外し忘れ・OGP・favicon・計測タグ。"""
    bad, warn = [], []
    # ★提示用のリンクでは noindex が入っているのが正しい。本番公開の直前に外す。
    noindex = bool(re.search(r'<meta[^>]+name=["\']robots["\'][^>]*noindex', html, re.I))
    for k, label in (("og:title", "OGPタイトル"), ("og:image", "OGP画像"), ("og:description", "OGP説明")):
        if f'property="{k}"' not in html and f"property='{k}'" not in html:
            warn.append(label)
    if 'rel="icon"' not in html and "rel='icon'" not in html and 'rel="shortcut icon"' not in html:
        warn.append("favicon")
    if not re.search(r"gtag\(|googletagmanager|GTM-|analytics", html, re.I):
        warn.append("計測タグ")
    msg = []
    msg.append("noindex あり＝提示用。本番公開の前に外す" if noindex else "noindex なし＝本番公開できる状態")
    if warn:
        msg.append("未設定: " + " / ".join(warn) + "（提示用なら不要）")
    return ("warn" if (noindex or warn) else "ok", " ／ ".join(msg))


def check_secrets(src):
    """公開リポに出してはいけないもの。publish_guard と同じ観点を1ファイルで見る。"""
    html = open(src, encoding="utf-8").read()
    hit = []
    for m in re.finditer(r"[0-9][0-9,]{2,}\s*円", html):
        hit.append(f"金額「{m.group(0)}」")
    for m in re.finditer(r"/Users/[A-Za-z0-9_.-]+/", html):
        hit.append(f"手元のパス「{m.group(0)}」")
    for m in re.finditer(r"(sk-[A-Za-z0-9]{16,}|AIza[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,})", html):
        hit.append("APIキーらしき文字列")
    # 金額は料金表のあるLPでは正しい。ページに「料金」があれば許す（節見出しが「費用」の料金の節も同じ扱い：netrex-a6 12/3）
    if hit and all(h.startswith("金額") for h in hit) and re.search(r"料金|入会金|税込|<h2[^>]*>\s*費用\s*</h2>", html):
        return ("ok", f"金額はあるが料金表のページ（{len(hit)}件）。手元のパス・鍵は無い")
    return ("ng", " / ".join(sorted(set(hit))[:5])) if hit else ("ok", "金額・手元のパス・鍵とも無い")


def check_motion(html):
    """動き。出る順が DOM の順になっているか（data-d が並べ替えで取り残されていないか）。

    ★実際に起きた事故：カードを並べ替えたのに data-d が元のカードに付いたままで、
      「4つの特徴」が 3→4→1→2 の順に出た。目では気づきにくいので機械で見る。
    ★見るのは【同じ親の兄弟どうし】だけ。見出しと一覧のように役目が違うものは
      別の束なので、まとめて比べると誤検出になる（セクション単位で見て実際に外した）。
    """
    from html.parser import HTMLParser

    VOID = {"br", "img", "hr", "input", "meta", "link", "source", "area", "base", "col",
            "embed", "param", "track", "wbr"}

    class P(HTMLParser):
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self.stack = [("#root", 0)]
            self.nid = 0
            self.groups = {}     # 親の識別子 → [(出現順, data-d, 目印)]

        def handle_starttag(self, tag, attrs):
            a = dict(attrs)
            self.nid += 1
            if "data-d" in a:
                try:
                    d = int(str(a["data-d"]).strip())
                except ValueError:
                    d = None
                if d is not None:
                    key = self.stack[-1]
                    lab = (a.get("class") or tag).split(" ")[0]
                    self.groups.setdefault(key, []).append((self.nid, d, lab))
            if tag not in VOID:
                self.stack.append((a.get("class", tag).split(" ")[0], self.nid))

        def handle_startendtag(self, tag, attrs):
            self.handle_starttag(tag, attrs)

        def handle_endtag(self, tag):
            if len(self.stack) > 1 and tag not in VOID:
                self.stack.pop()

    p = P()
    p.feed(html)
    total = sum(len(v) for v in p.groups.values())
    if not total:
        return ("ok", "data-d による順番指定は無い（順番の事故は起きない作り）")
    bad = []
    for (pname, _), items in p.groups.items():
        if len(items) < 2:
            continue
        ds = [d for _, d, _ in items]
        if ds != sorted(ds):
            labs = [lab for _, _, lab in items]
            bad.append(f"{pname} の中：{'→'.join(map(str, ds))}（並びは {'／'.join(labs[:4])}）")
    if bad:
        return ("ng", "出る順が DOM の順と違う: " + " / ".join(bad[:4]))
    return ("ok", f"出る順は DOM の順（data-d {total}箇所）。"
                  f"最初から見えていないかは5幅の撮影で判定")


def check_sibling(vid):
    """同じクライアントの別LPと、共通部分の文言が食い違っていないか。

    ★実際に起きた事故：「フッターの（明光ネットワークジャパン）はいらない」を
      小学生向け(esl17)だけに反映し、オンライン校(esl16)に入れ忘れた。
      同じ施主の別LPは共通部品を使い回すので、片方だけ直すと必ずずれる。
    ★見るのはフッターの法的リンク（会社概要・プライバシーポリシー等）だけ。
      本文まで比べると、そもそも別のLPなので差だらけになって使えない。
    """
    reg = _reg()
    if not reg:
        return ("skip", "台帳が読めない")
    me = next(((pr, v) for pr in reg["projects"] for v in pr["versions"]
               if v["id"] == vid), None)
    if not me:
        return ("skip", "この版が台帳に無い")
    mypro, _ = me
    client = mypro.get("client")
    if not client:
        return ("skip", "クライアント名が台帳に無い")

    def legal(vid_):
        f = os.path.join(ROOT, "docs", vid_, "index.html")
        if not os.path.isfile(f):
            return None
        h = open(f, encoding="utf-8").read()
        return re.findall(r'class="ftc__legal-a"[^>]*>([^<]+)<', h)

    mine = legal(vid)
    if not mine:
        return ("skip", "フッターの法的リンクが見つからない（この作りではない）")

    diff = []
    for pr in reg["projects"]:
        if pr.get("client") != client or pr["id"] == mypro["id"]:
            continue
        live = [v for v in pr["versions"] if v.get("status") in ("shown", "internal")]
        if not live:
            continue
        other = live[-1]
        got = legal(other["id"])
        if got and got != mine:
            frozen = "（クライアントに提示中なので直せない）" if other["status"] == "shown" else ""
            diff.append(f"{pr['name']} の {other['id']}: "
                        f"{' / '.join(got)}{frozen}")
    if diff:
        return ("ng", f"フッターの表記が別LPと違う（こちらは {' / '.join(mine)}）: "
                      + " ／ ".join(diff))
    return ("ok", f"同じ施主の別LPとフッターの表記が揃っている（{' / '.join(mine)}）")


def run_checklist(src, vid, out_json):
    """checklist.json に沿って判定し、結果を JSON で残す。"""
    try:
        cl = json.load(open(os.path.join(ROOT, "checklist.json"), encoding="utf-8"))["items"]
    except Exception:
        return None
    html = open(src, encoding="utf-8").read()
    lines = plain(html)
    base = os.path.dirname(src)
    p, v = find_version(vid)
    # ★原稿は「この版に記録されたもの」。無ければ派生元をたどる。
    #   最新の原稿を勝手に当てない（原稿が来る前の版と比べると、差分が全部嘘になる）。
    sp = None
    if p and v:
        by, cur, seen = {x["id"]: x for x in p["versions"]}, v, set()
        while cur and cur["id"] not in seen:
            if cur.get("script"):
                sp = os.path.join(ROOT, "scripts", p["id"], cur["script"] + ".md")
                break
            seen.add(cur["id"])
            cur = by.get(cur.get("parent"))

    fns = {"wording": lambda: check_wording(lines),
           # ★<title>/<meta> の文字で本文の抜けが隠れる（タグ行を消しても題名が一致して通った）。本文だけで見る
           "script-diff": lambda: check_script(plain(re.sub(r"(?is)<head\b.*?</head>", " ", html)), sp),
           "self-consistency": lambda: check_self(html),
           "html-nest": lambda: check_nesting(html),
           "links": lambda: check_links(html, base),
           "lineage": lambda: check_lineage(vid),
           "sibling": lambda: check_sibling(vid),
           "motion": lambda: check_motion(html),
           "publish": lambda: check_publish(html),
           "secrets": lambda: check_secrets(src)}
    res = []
    for it in cl:
        if it["id"] in fns:
            st, msg = fns[it["id"]]()
        elif it["id"] in ("responsive", "orphan-line"):
            st, msg = ("pending", "5幅の撮影で判定")
        elif it["by"] == "human":
            st, msg = ("human", it["what"])
        elif it["by"] == "claude":
            st, msg = ("claude", "私が意味を見る（context/<案件>.md を前提に）")
        else:
            st, msg = ("todo", "自動判定はこれから")
        res.append({"id": it["id"], "group": it["group"], "name": it["name"],
                    "by": it["by"], "state": st, "msg": msg})
    return res


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("html")
    ap.add_argument("--ref", help="選んだデザイン案の画像。実装と並べた画像を作る")
    ap.add_argument("--out", default=os.path.expanduser("~/Desktop/lp_check.png"))
    a = ap.parse_args()

    src = os.path.abspath(os.path.expanduser(a.html))
    if not os.path.exists(src):
        sys.exit(f"  ★ファイルが無い: {src}")
    if not os.path.exists(SHOT):
        sys.exit(f"  ★撮影スクリプトが無い: {SHOT}")

    tmp = tempfile.mkdtemp(prefix="lpcheck_")
    page = os.path.join(tmp, "page.html")
    prep(src, page)
    # 相対パスの画像を読ませるため、元の隣に置く
    side = os.path.join(os.path.dirname(src), "_check_tmp.html")
    shutil.copy(page, side)

    say(f"\n■ {os.path.basename(os.path.dirname(src))} を {len(WIDTHS)}幅で検査", "b")
    shots, ng = [], []
    shot_flags = []
    flag_by_w = []
    try:
        for w in WIDTHS:
            png = os.path.join(tmp, f"{w}.png")
            if not shoot(side, png, w):
                say(f"  {w:>5}px  撮影に3回失敗（後で手で見る）", "y")
                ng.append(f"{w}px 撮影失敗")
                continue
            v = read_badge(png, w)
            fl = read_flags(png)
            shot_flags.append(fl)
            flag_by_w.append((w, fl))
            say(f"  {w:>5}px  {v}", "g" if v == "OK" else ("r" if v == "NG" else "y"))
            if v != "OK":
                ng.append(f"{w}px {v}")
            shots.append((w, png))
        # 🚨 検出の中身は画素に載らない。1440pxで1回だけDOMを読む。
        #    これが無いと _check.json は「5幅のいずれかで検出」しか持てず、
        #    「どこ・何が・どう直すか」を書くという決めごとを機械の項目が破ることになる。
        #    🚨 side（元の隣に置いた撮影用コピー）は finally で消えるので、
        #       必ず try の中で読む。外に出すと毎回空になる。
        # 🚨 1440pxだけ読むと、狭い幅でしか出ない指摘（改行の余裕・揃い）の詳細が
        #    永遠に拾えず「5幅のいずれかで検出」のままになる（2026-09-11に実際そうなった）。
        #    → ngマーカーが立った幅も読む。上限3幅（1幅17秒かかるので）。
        detail = {"out": [], "soft": [], "rules": [], "gone": []}
        gone_by_w = {}
        if shots:
            # 🚨 375px は必ず読む。「スマホのFVは写真をCTAより上に」は狭い幅でしか
            #    判定できない決めごとで、赤が出ていない幅だけ読むと永久に見ない。
            want = [1440, 375]
            hot = sorted(((sum(1 for x in f if x == "ng"), w) for w, f in flag_by_w),
                         reverse=True)
            for n, w in hot:
                if n and w not in want and len(want) < 3:
                    want.append(w)
            for w in want:
                d = dump_detail(side, w)
                tag = "" if w == 1440 else f"［{w}px］"
                detail["rules"] += d.get("rules") or []
                gone_by_w[w] = set(d.get("gone") or [])
                for k2 in ("out", "soft"):
                    for m in d.get(k2) or []:
                        if (tag + m) not in detail[k2] and m not in detail[k2]:
                            detail[k2].append(tag + m)
    finally:
        if os.path.exists(side):
            os.remove(side)

    if not shots:
        sys.exit("  ★1枚も撮れなかった")

    # 5枚を1枚にまとめる（あなたが目で見るのはこれだけ）
    tw = 380
    tiles = []
    for w, png in shots:
        im = Image.open(png).convert("RGB")
        # 中身の下端まで
        px = im.load()
        last = im.height - 1
        for y in range(im.height - 1, 0, -60):
            if any(sum(px[x, y]) < 700 for x in range(0, min(w, im.width), 40)):
                last = y
                break
        im = im.crop((0, 0, min(w, im.width), min(last + 60, im.height)))
        tiles.append((w, im.resize((tw, int(im.height * tw / im.width)), Image.LANCZOS)))
    H = max(t.height for _, t in tiles) + 26
    sheet = Image.new("RGB", (tw * len(tiles) + 8 * (len(tiles) - 1), H), (222, 224, 228))
    from PIL import ImageDraw
    d = ImageDraw.Draw(sheet)
    x = 0
    for w, t in tiles:
        d.text((x + 4, 6), f"{w}px", fill=(15, 15, 15))
        sheet.paste(t, (x, 24))
        x += tw + 8
    sheet.save(a.out)
    say(f"\n  ○ まとめ画像: {a.out}", "g")

    # ★レビュー画面（原稿・実物・指摘の3列）が使う 1440px の全体像を版の隣に残す
    wide = dict(shots).get(1440)
    if wide:
        im = Image.open(wide).convert("RGB")
        w = 720
        im.resize((w, int(im.height * w / im.width)), Image.LANCZOS)\
          .save(os.path.join(os.path.dirname(src), "_shot.jpg"), quality=82, optimize=True)
        say("  ○ 実物の縦長スクショ: _shot.jpg", "g")

    if a.ref and os.path.exists(os.path.expanduser(a.ref)):
        ref = Image.open(os.path.expanduser(a.ref)).convert("RGB")
        big = Image.open(shots[0][1]).convert("RGB").crop((0, 0, WIDTHS[0], min(4600, Image.open(shots[0][1]).height)))
        cw = 620
        A = ref.resize((cw, int(ref.height * cw / ref.width)), Image.LANCZOS)
        B = big.resize((cw, int(big.height * cw / big.width)), Image.LANCZOS)
        cmp_ = Image.new("RGB", (cw * 2 + 10, max(A.height, B.height) + 24), (222, 224, 228))
        dd = ImageDraw.Draw(cmp_)
        dd.text((4, 6), "選んだ案", fill=(15, 15, 15))
        dd.text((cw + 14, 6), "実装", fill=(15, 15, 15))
        cmp_.paste(A, (0, 24)); cmp_.paste(B, (cw + 10, 24))
        p2 = a.out.replace(".png", "_ref.png")
        cmp_.save(p2)
        say(f"  ○ 案との比較: {p2}", "g")

    # ── チェックリストの判定を JSON で残す（画面がこれを読む） ──
    vid = os.path.basename(os.path.dirname(src))
    items = run_checklist(src, vid, None)
    try:
        cl_items = json.load(open(os.path.join(ROOT, "checklist.json"),
                                  encoding="utf-8"))["items"]
    except Exception:
        cl_items = []
    if items:
        # 撮影で得たフラグ（5幅ぶん）を項目へ振り分ける。1幅でも ng なら ng
        order = ["responsive", "orphan-line", "br-margin", "embed-controls",
                 "alignment", "contrast", "h2-uniform", "content-gone", "kinsoku",
                 "overlap", "text-contrast", "fv-busy", "fv-deco", "fv-wrap", "box-hole", "card-inner", "motion-calm",
                 "cell-overflow", "letter-spread"]
        # 🚨 マーカーが読めない（"?"）のを「ok」にしてはいけない。
        #    probe が途中で例外を投げるとマーカーが描かれず、全項目が緑に見える。
        #    2026-09-11 に実際に踏んだ（alignment を足した直後、6件の上限で
        #    本命に届かず＝別の原因だったが、読めない時に通す作りは同じ穴）。
        okmsg = {"responsive": "5幅とも崩れなし", "orphan-line": "孤立した行なし",
                 "br-margin": "明示改行はどの区間も1割以上の余りがある（実機で溢れにくい）",
                 "embed-controls": "動画は280px以上あり、allow に fullscreen も入っている",
                 "alignment": "横に並ぶ要素の上端・下端は5px以内でそろっている",
                 "contrast": "罫・枠は地との差が1.35以上ある",
                 "h2-uniform": "節見出しは全節で同じ級数・太さ・行送り",
                 "content-gone": "隠れて消えている中身は無い（タブ・FAQは正常）",
                 "kinsoku": "行頭に落ちてはいけない字は無い（全幅で実測）",
                 "overlap": "文字と写真の矩形は重なっていない（5幅で実測）",
                 "text-contrast": "単色の地の上の文字はすべて基準以上（大きい字3.0・本文4.5）",
                 "fv-busy": "1画面目（1024px以上）の地・枠・影のある部品は9個以下・作りは5種類以下",
                 "fv-deco": "1画面目（1024px以上）の飾りは9個以下で、左右の面積の差は1.4倍未満",
                 "fv-wrap": "1画面目の横並び（2〜5個）は、折り返しても段ごとの個数がそろっている",
                 "box-hole": "角丸の箱の中で、中身の下に150px以上（箱の高さの35%以上）の空きは無い",
                 "card-inner": "横に並ぶ同じ作りのカードは、本文の書き出しの位置が8px以内でそろっている",
                 "motion-calm": "1画面目で動く飾りは6個未満か、平均して同時に動くのが2.5個以下",
                 "cell-overflow": "表のセルの中の文字は、どれも自分の列に収まっている（5幅で実測）",
                 "letter-spread": "両端揃えの行で字間が広がりすぎている所は無い（5幅で実測・1字あたり2.5px未満）"}
        # 検出文の頭の言葉で項目に振り分ける。probe が push する文言と対応させる
        MARK = {
            "responsive":     ("横スクロール", "画面外", "切れている"),
            "orphan-line":    ("最終行が1〜2文字",),
            "br-margin":      ("明示改行の余り",),
            "embed-controls": ("全画面ボタン",),
            "alignment":      ("高さ・位置がそろっていない",),
            "contrast":       ("地との差が小さくて",),
            "h2-uniform":     ("節見出しが節ごとに違う",),
            "content-gone":   ("出るはずの中身が消えている",),
            "kinsoku":        ("行頭に落ちてはいけない字",),
            "overlap":        ("文字が写真に被っている",),
            "text-contrast":  ("文字が地に沈んで読めない",),
            "fv-busy":        ("1画面目の部品が多い",),
            "fv-deco":        ("1画面目の飾りが多いか片寄っている",),
            "fv-wrap":        ("横並びが途中で折り返して",),
            "box-hole":       ("箱の中に大きな空きがある",),
            "card-inner":     ("カードの中の見出しと本文の位置がそろっていない",),
            "motion-calm":    ("飾りが一度にたくさん動いている",),
            "cell-overflow":  ("セルから文字がはみ出している",),
            "letter-spread":  ("両端揃えで字間が広がっている",),
        }
        allmsg = (detail.get("out") or []) + (detail.get("soft") or [])
        found = {}
        for k2, keys in MARK.items():
            hits = [m for m in allmsg if any(x in m for x in keys)]
            if hits:
                found[k2] = " ／ ".join(hits)[:900]

        for k, name in enumerate(order):
            st = "ok"
            unknown = False
            for f in shot_flags:
                if k >= len(f) or f[k] == "?":
                    unknown = True
                elif f[k] == "ng":
                    st = "ng"; break
            if st == "ok" and unknown:
                st = "pending"
            for it in items:
                if it["id"] == name:
                    it["state"] = st if shot_flags else "skip"
                    if st == "ok":
                        it["msg"] = okmsg[name]
                    elif st == "pending":
                        it["msg"] = ("★判定できていない（画面の左上にマーカーが出ていない＝"
                                     "計測が途中で落ちた可能性）")
                    else:
                        # ★どこの何が、を出す。無ければ従来の文に落とす
                        it["msg"] = found.get(
                            name, "5幅のいずれかで検出（まとめ画像の左上を見る）")
                        if name in found:
                            it["where"] = found[name][:300]
                            it["what"] = found[name][:300]
                            it["how"] = HOW.get(name, "")
        # ── 消えている中身は「どの幅でも1つも見えない」ものだけ事故とみなす。
        #   🚨 ある幅だけ隠すのはレスポンシブの出し分け＝正しい作り。幅をまたいで
        #      共通して消えているものだけが事故（タブの仕掛けを外した、JSのクラス
        #      付与が外れた など）。2026-09-11、SHARE /4 の .fcaps で誤検出した。
        if len(gone_by_w) >= 2:
            common = set.intersection(*gone_by_w.values())
            for it in items:
                if it["id"] != "content-gone":
                    continue
                if common:
                    msg = detail_gone_msg(detail, common)
                    it["state"] = "ng"
                    it["msg"] = it["where"] = it["what"] = msg
                    it["how"] = HOW.get("content-gone", "")
                else:
                    it["state"] = "ok"
                    it["msg"] = "隠れて消えている中身は無い（幅ごとの出し分けは正常）"
                    # 🚨 where/what を消さないと、通ったのに前の検出文が画面に残る
                    for f in ("where", "what", "how"):
                        it.pop(f, None)
        # ★私が画像を見て書いた「どこ・何が・どう直すか」を、再実行で消さない。
        #   ただしページが変わっていたら見直しが必要なので、その時だけ捨てて claude に戻す。
        import hashlib
        dst = os.path.join(os.path.dirname(src), "_check.json")
        sig = hashlib.sha1(open(src, "rb").read()).hexdigest()[:12]
        keep = {}
        if os.path.exists(dst):
            try:
                old_ = json.load(open(dst, encoding="utf-8"))
                if old_.get("sig") == sig:            # ページが変わっていない
                    for it in old_.get("items", []):
                        if it.get("by") == "claude" and (it.get("what") or it.get("how")):
                            keep[it["id"]] = it
            except Exception:
                pass
        for it in items:
            k = keep.get(it["id"])
            if not k:
                continue
            it["state"] = k.get("state", it["state"])
            for f in ("where", "what", "how"):
                if k.get(f):
                    it[f] = k[f]
        n_keep = len(keep)
        out = {"version": vid, "sig": sig,
               "at": __import__("datetime").datetime.now().strftime("%Y-%m-%d %H:%M"),
               "items": items}
        json.dump(out, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        say("\n── チェックリスト ──", "b")
        mark = {"ok": ("○", "g"), "ng": ("✗", "r"), "warn": ("△", "y"), "skip": ("−", "y"),
                "todo": ("…", "y"), "human": ("□", "y"), "claude": ("◇", "y")}
        for it in items:
            m, c = mark.get(it["state"], ("?", ""))
            txt = it.get("what") or it.get("how") or it["msg"]
            say(f"  {m} {it['name']:<16} {txt[:62]}", c)
        # ── 我々の決めごと（別の層。欠陥ではないので止めない）
        hr = house_rules(src, detail.get("rules"))
        if hr:
            say("\n── 我々の決めごと ──", "b")
            hmark = {"ok": ("○", "g"), "ng": ("✗", "r"), "skip": ("−", "y")}
            for r in hr:
                m, c = hmark[r["state"]]
                tail = r["note"] if r["state"] != "ok" else r["what"]
                say(f"  {m} {r['name']:<26} {tail[:52]}", c)
            broke = [r for r in hr if r["state"] == "ng"]
            if broke:
                say("\n  ◇ 決めごとから外れている（止めない。外すなら理由を書く）", "y")
                for r in broke:
                    say(f"     ・{r['name']}：{r['note'][:80]}")
                    say(f"       なぜ: {r['why'][:100]}")
            out["rules"] = hr
            json.dump(out, open(dst, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        if n_keep:
            say(f"\n  ・前回私が見た判定 {n_keep}件はそのまま残した（ページが変わっていないため）")
        else:
            need = [i["name"] for i in items if i["state"] == "claude"]
            if need:
                say(f"\n  ▲ 私が画像を見て埋める項目が {len(need)}件（{'・'.join(need)}）。"
                    f"\n    _shot.jpg を見て _check.json に where/what/how を書く。"
                    f"\n    それをしないと画面に「私が意味を見る」としか出ず、So には何も伝わらない", "y")
        # ★止めるのは【機械が測ったもの】だけ。
        #   私が画像を見て「こうした方がよい」と思ったものは提案であって、
        #   直す必要が無い可能性がある。判断は So。勝手に止めない・勝手に直さない。
        # ★止めるのは【実測で崩れているもの】だけ。
        #   blocking:false（実機で溢れそう、などの予測）は見立てとして出すに留める。
        blk = {i["id"] for i in cl_items if i.get("blocking", True)}
        bad  = [i for i in items if i["state"] == "ng"
                and i["by"] == "machine" and i["id"] in blk]
        mine = [i for i in items if i["state"] == "ng"
                and (i["by"] != "machine" or i["id"] not in blk)]
        ng = [x for x in ng if "px NG" not in x]      # 内訳は下のリストで出す
        if bad:
            ng.append("チェックリスト " + "・".join(i["name"] for i in bad))
        if mine:
            say("\n  ◇ 直した方がよさそう（止めない。直すかはあなたが決める）", "y")
            for i in mine:
                say(f"     ・{i['name']}：{(i.get('what') or i['msg'])[:70]}")
                if i.get("how"):
                    say(f"       → {i['how'][:110]}")

    if ng:
        say("\n  ★通っていない: " + " / ".join(ng), "r")
        say("  直してから出す。この状態でリンクを渡さない。", "r")
        sys.exit(1)
    say("\n  ○ 機械の判定は全部通った。リンクを渡してよい。", "g")
    say("    レビュー: https://saussure1234.github.io/design-library/lp/review.html"
        f"?v={os.path.basename(os.path.dirname(src))}")


if __name__ == "__main__":
    main()
