export type Edit = { row: number; source: string; target: string; value: string; reason: string; original: string };
type Cells = Record<string, Edit>;
type State = { past: Cells[]; cells: Cells; future: Cells[] };
type Action = { type: "undo" | "redo" | "discard" } | { type: "set"; key: string; edit?: Edit };
export const empty: State = { past: [], cells: {}, future: [] };

export function draft(state: State, action: Action): State {
  const { past, cells, future } = state;
  switch (action.type) {
    case "undo":
      return past.length ? { cells: past[past.length-1], past: past.slice(0,-1), future: [cells,...future] } : state;
    case "redo":
      return future.length ? { cells: future[0], past: [...past,cells], future: future.slice(1) } : state;
    case "discard":
      return empty;
    case "set": {
      const next = { ...cells };
      if (action.edit) next[action.key] = action.edit;
      else delete next[action.key];
      return { cells: next, past: [...past.slice(-79),cells], future: [] };
    }
  }
}
