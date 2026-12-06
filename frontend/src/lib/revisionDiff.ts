/**
 * Block-then-inline document diff for Revision Compare.
 * Positions are mapped onto the tip (current) ProseMirror document.
 */

export type DiffChangeType = "insert" | "delete" | "replace";

export type DiffChange = {
  id: string;
  type: DiffChangeType;
  /** Tip doc position where deleted text should appear (widget). */
  delPos?: number;
  delText?: string;
  /** Inclusive tip range of inserted text [from, to). */
  insFrom?: number;
  insTo?: number;
  insText?: string;
};

type Token = { text: string; from: number; to: number };

function tokenizeWords(text: string, basePos: number): Token[] {
  const tokens: Token[] = [];
  const re = /(\s+|[^\s]+)/g;
  let m: RegExpExecArray | null;
  while ((m = re.exec(text))) {
    tokens.push({
      text: m[0],
      from: basePos + m.index,
      to: basePos + m.index + m[0].length,
    });
  }
  return tokens;
}

/** Myers-ish LCS backtrack for short sequences (block/word lists). */
function diffArrays<T>(
  a: T[],
  b: T[],
  eq: (x: T, y: T) => boolean
): Array<{ type: "equal" | "del" | "ins"; a?: T; b?: T }> {
  const n = a.length;
  const m = b.length;
  const max = n + m;
  const v = new Map<number, number>();
  v.set(1, 0);
  const trace: Map<number, number>[] = [];

  outer: for (let d = 0; d <= max; d++) {
    const vCopy = new Map(v);
    trace.push(vCopy);
    for (let k = -d; k <= d; k += 2) {
      let x: number;
      if (k === -d || (k !== d && (v.get(k - 1) ?? 0) < (v.get(k + 1) ?? 0))) {
        x = v.get(k + 1) ?? 0;
      } else {
        x = (v.get(k - 1) ?? 0) + 1;
      }
      let y = x - k;
      while (x < n && y < m && eq(a[x], b[y])) {
        x++;
        y++;
      }
      v.set(k, x);
      if (x >= n && y >= m) break outer;
    }
  }

  const ops: Array<{ type: "equal" | "del" | "ins"; a?: T; b?: T }> = [];
  let x = n;
  let y = m;
  for (let d = trace.length - 1; d >= 0; d--) {
    const vPrev = trace[d];
    const k = x - y;
    let prevK: number;
    if (
      k === -d ||
      (k !== d && (vPrev.get(k - 1) ?? 0) < (vPrev.get(k + 1) ?? 0))
    ) {
      prevK = k + 1;
    } else {
      prevK = k - 1;
    }
    const prevX = vPrev.get(prevK) ?? 0;
    const prevY = prevX - prevK;
    while (x > prevX && y > prevY) {
      x--;
      y--;
      ops.push({ type: "equal", a: a[x], b: b[y] });
    }
    if (d === 0) break;
    if (x === prevX) {
      y--;
      ops.push({ type: "ins", b: b[y] });
    } else {
      x--;
      ops.push({ type: "del", a: a[x] });
    }
  }
  ops.reverse();
  return ops;
}

type BlockSpan = { text: string; from: number; to: number };

/** Collect textblock spans from a PM doc (paragraph-like nodes). */
export function collectBlocks(doc: {
  descendants: (
    f: (node: { isTextblock: boolean; textContent: string }, pos: number) => void
  ) => void;
}): BlockSpan[] {
  const blocks: BlockSpan[] = [];
  doc.descendants((node, pos) => {
    if (!node.isTextblock) return;
    const from = pos + 1;
    const text = node.textContent;
    const to = from + text.length;
    blocks.push({ text, from, to });
  });
  return blocks;
}

let changeSeq = 0;
function nextChangeId(): string {
  changeSeq += 1;
  return `c${changeSeq}`;
}

function wordDiffBlock(
  baseText: string,
  tipText: string,
  tipFrom: number
): DiffChange[] {
  const baseToks = tokenizeWords(baseText, 0);
  const tipToks = tokenizeWords(tipText, tipFrom);
  const ops = diffArrays(
    baseToks,
    tipToks,
    (a, b) => a.text === b.text
  );

  const changes: DiffChange[] = [];
  let i = 0;
  while (i < ops.length) {
    const op = ops[i];
    if (op.type === "equal") {
      i++;
      continue;
    }
    const dels: Token[] = [];
    const ins: Token[] = [];
    while (i < ops.length && ops[i].type !== "equal") {
      if (ops[i].type === "del" && ops[i].a) dels.push(ops[i].a!);
      if (ops[i].type === "ins" && ops[i].b) ins.push(ops[i].b!);
      i++;
    }
    const delText = dels.map((t) => t.text).join("");
    const insText = ins.map((t) => t.text).join("");
    if (!delText && !insText) continue;

    const id = nextChangeId();
    if (delText && insText) {
      const insFrom = ins[0].from;
      const insTo = ins[ins.length - 1].to;
      changes.push({
        id,
        type: "replace",
        delPos: insFrom,
        delText,
        insFrom,
        insTo,
        insText,
      });
    } else if (delText) {
      let pos = tipFrom;
      for (let j = i - 1; j >= 0; j--) {
        if (ops[j].type === "equal" && ops[j].b) {
          pos = ops[j].b!.to;
          break;
        }
      }
      for (let j = i; j < ops.length; j++) {
        if (ops[j].type === "equal" && ops[j].b) {
          pos = ops[j].b!.from;
          break;
        }
        if (ops[j].type === "ins" && ops[j].b) {
          pos = ops[j].b!.from;
          break;
        }
      }
      changes.push({
        id,
        type: "delete",
        delPos: pos,
        delText,
      });
    } else if (insText) {
      changes.push({
        id,
        type: "insert",
        insFrom: ins[0].from,
        insTo: ins[ins.length - 1].to,
        insText,
      });
    }
  }
  return changes;
}

/**
 * Diff base (older) vs tip (current) PM docs. Changes are positioned on tip.
 */
export function diffDocuments(
  baseDoc: {
    descendants: (
      f: (
        node: { isTextblock: boolean; textContent: string },
        pos: number
      ) => void
    ) => void;
  },
  tipDoc: {
    descendants: (
      f: (
        node: { isTextblock: boolean; textContent: string },
        pos: number
      ) => void
    ) => void;
  }
): DiffChange[] {
  changeSeq = 0;
  const baseBlocks = collectBlocks(baseDoc);
  const tipBlocks = collectBlocks(tipDoc);
  const ops = diffArrays(baseBlocks, tipBlocks, (a, b) => a.text === b.text);
  const changes: DiffChange[] = [];

  let i = 0;
  while (i < ops.length) {
    const op = ops[i];
    if (op.type === "equal") {
      i++;
      continue;
    }
    const dels: BlockSpan[] = [];
    const ins: BlockSpan[] = [];
    while (i < ops.length && ops[i].type !== "equal") {
      if (ops[i].type === "del" && ops[i].a) dels.push(ops[i].a!);
      if (ops[i].type === "ins" && ops[i].b) ins.push(ops[i].b!);
      i++;
    }

    if (dels.length === 1 && ins.length === 1) {
      changes.push(...wordDiffBlock(dels[0].text, ins[0].text, ins[0].from));
      continue;
    }

    // Unpaired block deletes/inserts
    const pairCount = Math.min(dels.length, ins.length);
    for (let p = 0; p < pairCount; p++) {
      changes.push(...wordDiffBlock(dels[p].text, ins[p].text, ins[p].from));
    }
    for (let p = pairCount; p < dels.length; p++) {
      let pos = tipBlocks[0]?.from ?? 1;
      for (let j = i; j < ops.length; j++) {
        if (ops[j].type === "equal" && ops[j].b) {
          pos = ops[j].b!.from;
          break;
        }
        if (ops[j].type === "ins" && ops[j].b) {
          pos = ops[j].b!.from;
          break;
        }
      }
      for (let j = i - 1; j >= 0; j--) {
        if (ops[j].type === "equal" && ops[j].b) {
          pos = ops[j].b!.to;
          break;
        }
      }
      changes.push({
        id: nextChangeId(),
        type: "delete",
        delPos: pos,
        delText: dels[p].text,
      });
    }
    for (let p = pairCount; p < ins.length; p++) {
      changes.push({
        id: nextChangeId(),
        type: "insert",
        insFrom: ins[p].from,
        insTo: ins[p].to,
        insText: ins[p].text,
      });
    }
  }

  return changes;
}
