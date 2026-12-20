export const recipes = {
  "format-json": "Format JSON",
  "sandbox-id": "Check sandbox identity",
  "sandbox-delay": "Run a 15 second delay",
};
export type Recipe = keyof typeof recipes;
export type Status =
  "pending" | "running" | "cancelling" | "cancelled" | "passed" | "failed";
export type Task = {
  id: string;
  title: string;
  status: Status;
  created_at: string;
  recipe: Recipe;
};
export type Overview = {
  owner: string;
  counts: Partial<Record<Status, number>>;
  tasks: Task[];
};
export type Log = { at: string; stream: string; message: string };
export type Detail = Task & {
  events: Log[];
  checks: { name: string; passed: boolean }[];
  patch: string;
};
export const active = (status: Status) =>
  ["pending", "running", "cancelling"].includes(status);

export class Control {
  constructor(private readonly token: string) {}

  private async request(path: string, options: RequestInit = {}) {
    const response = await fetch("/api/v1/control/tasks" + path, {
      ...options,
      headers: {
        Authorization: "Bearer " + this.token,
        "Content-Type": "application/json",
      },
      cache: "no-store",
      redirect: "error",
    });
    if (!response.ok) {
      if (response.status === 401)
        throw new Error("Access key rejected. Try again.");
      if (response.status === 422)
        throw new Error("Check your title and input length.");
      if (response.status === 409) throw new Error("Task already finished.");
      throw new Error(
        "Control service unavailable. Check the API and database.",
      );
    }
    return response;
  }

  async overview(): Promise<Overview> {
    return (await this.request("")).json();
  }
  async detail(id: string): Promise<Detail> {
    return (await this.request("/" + id)).json();
  }
  async create(title: string, recipe: Recipe, source: string): Promise<Task> {
    return (
      await this.request("", {
        method: "POST",
        body: JSON.stringify({ title, recipe, source }),
      })
    ).json();
  }
  async cancel(id: string) {
    await this.request("/" + id + "/cancel", { method: "POST" });
  }

  // Fetch lets the browser send the bearer key in a header, even for streams.
  async watch(
    id: string,
    signal: AbortSignal,
    receive: (status: Status, events: Log[]) => void,
  ) {
    const response = await this.request("/" + id + "/events", { signal });
    const reader = response
      .body!.pipeThrough(new TextDecoderStream())
      .getReader();
    let buffer = "";
    let events: Log[] = [];
    while (true) {
      const { value, done } = await reader.read();
      if (done) throw new Error("Event stream closed early.");
      buffer += value;
      const frames = buffer.split("\n\n");
      buffer = frames.pop()!;
      for (const frame of frames) {
        if (!frame.startsWith("data: ")) continue;
        const data = JSON.parse(frame.slice(6));
        events = events.concat(data.events);
        receive(data.status, events);
        if (!active(data.status)) {
          await reader.cancel();
          return;
        }
      }
    }
  }
}
