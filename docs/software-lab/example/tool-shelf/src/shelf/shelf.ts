export type LoanResult = "lent" | "taken" | "unknown";

/** The tools of the workshop and who has them. A tool with borrower null is free. */
export class Shelf {
  #tools: Map<string, string | null>;

  constructor(ids: string[]) {
    this.#tools = new Map(ids.map((id) => [id, null]));
  }

  lend(tool: string, borrower: string): LoanResult {
    const current = this.#tools.get(tool);
    if (current === undefined) return "unknown";
    if (current !== null) return "taken";
    this.#tools.set(tool, borrower);
    return "lent";
  }

  list(): { id: string; lent: boolean }[] {
    return [...this.#tools].map(([id, borrower]) => ({ id, lent: borrower !== null }));
  }

  borrower(tool: string): string | null {
    return this.#tools.get(tool) ?? null;
  }
}
