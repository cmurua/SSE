// BroadcastChannel en memoria para tests: entrega cada mensaje a los demas
// canales abiertos con el mismo nombre, como el del navegador entre pestanas.
// Cada canal hace de una pestana. Se instala con
// `vi.stubGlobal("BroadcastChannel", FakeBroadcastChannel)`.
//
// A diferencia del navegador, entrega en el momento y no en una tarea
// aparte: los tests no tienen que esperar.
export class FakeBroadcastChannel extends EventTarget {
  static channels: FakeBroadcastChannel[] = [];

  static reset(): void {
    FakeBroadcastChannel.channels = [];
  }

  private closed = false;

  constructor(readonly name: string) {
    super();
    FakeBroadcastChannel.channels.push(this);
  }

  postMessage(data: unknown): void {
    if (this.closed) throw new Error("BroadcastChannel cerrado");
    for (const other of FakeBroadcastChannel.channels) {
      if (other === this || other.closed || other.name !== this.name) continue;
      // Copia, como el navegador (structured clone).
      other.dispatchEvent(new MessageEvent("message", { data: structuredClone(data) }));
    }
  }

  close(): void {
    this.closed = true;
  }
}
