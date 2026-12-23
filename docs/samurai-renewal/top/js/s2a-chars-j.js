window.__S2A_EXT = ({ SC, U, kf, ss, add, line, sig, PI, G }) => {
  SC.p4 = { P: 6.4, still: 1.0, fn(S) {
    const t = S.t, K = a => kf(t, a);
    U.ground(S);
    U.rect(S, 14, G - 96, 44, 96, { fill: 'lav' });
    for (let r = 0; r < 4; r++) for (let c = 0; c < 2; c++) U.rect(S, 22 + c * 16, G - 86 + r * 16, 9, 9, { fill: 'card', lw: .8 });
    const x = 172, f = -1, J0 = S.body({ x, f, obj: 'doc' }), R = J0.reach;
    const wDown = K([[0, 0], [1.8, 0], [2.3, 1], [4.6, 1], [5.1, 0], [6.4, 0]]);
    const wQ = K([[0, 0], [2.6, 0], [3.0, 1], [4.4, 1], [4.8, 0], [6.4, 0]]);
    const c = [x + f * R * .62, J0.shoulders[0][1] + R * (.3 + .28 * wDown)], dw = 18;
    const J = S.body({ x, f, role: 'cl', obj: 'doc', look: f * .8, tilt: wQ * .22, lean: -.04 * wQ,
      face: { eye: 'n', mouth: wQ > .5 ? 'o' : 'n', brow: wQ > .4 },
      hands: [J => add(c, [-dw * .45, 3]), J => add(c, [dw * .45, 3])] });
    S.char(J, { arms: false });
    U.doc(S, c[0], c[1], dw, 24, 0);
    S.arms(J);
    if (wQ > .01) { line(S, [[60, G - 64], [c[0] - dw * .7, c[1] - 4]], { dash: [3, 3], a: wQ }); U.qmark(S, (60 + c[0]) / 2 - 4, G - 76, 13, wQ) }
  } };
  SC.p5 = { P: 7.2, still: 5.8, fn(S) {
    const t = S.t, K = a => kf(t, a);
    U.ground(S);
    const bx = 22;
    [30, 46, 38].forEach((h, i) => U.rect(S, bx + i * 20, G - h, 13, h, { fill: i === 1 ? 'sky' : 'card' }));
    const px = 200, py = G - 108;
    line(S, [[px, py - 2], [px, G]], { lw: 1.3 });
    const fl = ss(4.4, 5.2, t) * (1 - ss(6.7, 7.1, t)), d = 1 - 2 * fl, by = py + 10;
    U.rect(S, px - 3, py - 3, 6, 3, { fill: 'card', lw: .8 });
    const bd = [[px, by - 7], [px + 20 * d, by - 7], [px + 29 * d, by], [px + 20 * d, by + 7], [px, by + 7]];
    if (Math.abs(d) > .04) { line(S, bd.concat([bd[0]]), { lw: 1.1 }) }
    if (fl > .6) sig(S, px + 22 * d, by, 5, ss(.6, 1, fl));
    const turn = t > 3.3 && t < 7.0, x = turn ? 128 : 118, f = turn ? 1 : -1;
    const wR = K([[0, 0], [.3, 1], [2.9, 1], [3.2, 0], [7.2, 0]]), wUp = K([[0, 0], [3.4, 0], [3.9, 1], [6.6, 1], [7.0, 0], [7.2, 0]]);
    const tgt = [bx + 26 + Math.sin(t * 13) * 4, G - 38];
    const J = S.body({ x, f, role: 'cl', obj: 'chart', lean: turn ? -.08 * wUp : .14 * wR, sweat: wR * .8, tilt: turn ? -.12 * wUp : 0,
      face: { eye: fl > .5 ? 'w' : 'n', mouth: fl > .5 ? 'o' : wR > .5 ? 's' : 'n', brow: wUp > .4 && fl < .5 },
      hands: [J => turn ? J.hang[0] : P(J.hang[0], tgt, wR), J => J.hang[1]] });
    S.char(J);
    if (turn && fl < .5) U.qmark(S, J.head[0] + 4, J.head[1] - J.hr - 8, 12, wUp * (1 - ss(.3, .5, fl)));
  } };
  function P(a, b, w) { return [a[0] + (b[0] - a[0]) * w, a[1] + (b[1] - a[1]) * w] }
};
