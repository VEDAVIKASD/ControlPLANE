import {
  createContext,
  useContext,
  useLayoutEffect,
  useRef,
  useState,
  ReactNode,
  FormEvent,
} from "react";
import { Copy } from "lucide-react";
import { Workspace, base } from "./client";
export const Context = createContext<{
  ws: Workspace;
  email: string;
  switchTo: (id: string) => void;
  list: Workspace[];
} | null>(null);
export function useSpace() {
  const c = useContext(Context)!;
  return {
    ...c,
    root: base + "/workspaces/" + c.ws.id,
    manager: ["admin", "owner"].includes(c.ws.role),
    builder: c.ws.role !== "viewer",
  };
}
export function Panel({
  title,
  children,
}: {
  title: string;
  children: ReactNode;
}) {
  return (
    <section className="box">
      <h2>{title}</h2>
      {children}
    </section>
  );
}
export function Wait({
  error,
  reload,
}: {
  error?: string;
  reload: () => void;
}) {
  return error ? (
    <section role="alert" className="box access-error">
      <h2>Unable to load workspace</h2>
      <p>{error}</p>
      <div className="row">
        <button className="primary" onClick={reload}>
          Retry
        </button>
        <a href="/">Return to ControlPlane</a>
      </div>
    </section>
  ) : (
    <div role="status" className="skel">
      Loading…
    </div>
  );
}
export function CopyValue({ value }: { value: string }) {
  const [status, set] = useState("Copy");
  return (
    <button
      type="button"
      onClick={() =>
        navigator.clipboard.writeText(value).then(
          () => set("Copied"),
          () => set("Select text to copy"),
        )
      }
    >
      <Copy size={14} />
      {status}
    </button>
  );
}
export function Modal({
  drawer = false,
  title,
  close,
  children,
}: {
  title: string;
  drawer?: boolean;
  close: () => void;
  children: ReactNode;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useLayoutEffect(() => {
    const d = ref.current!;
    d.showModal();
    return () => d.close();
  }, []);
  return (
    <dialog
      className={drawer ? "drawer" : undefined}
      ref={ref}
      aria-label={title}
      onCancel={close}
    >
      <div className="row">
        <h2>{title}</h2>
        <button onClick={close}>Close</button>
      </div>
      {children}
    </dialog>
  );
}
export function useAction() {
  const [busy, B] = useState(false),
    [error, E] = useState(""),
    [secret, S] = useState(""),
    [ok, O] = useState(""),
    [confirm, C] = useState<{ label: string; go: () => Promise<unknown> }>();
  async function run(fn: () => Promise<unknown>, message = "") {
    if (busy) return;
    B(true);
    E("");
    O("");
    try {
      await fn();
      O(message);
    } catch (e) {
      E((e as Error).message);
    } finally {
      B(false);
    }
  }
  function form(fn: (f: FormData) => Promise<unknown>, message = "") {
    return (ev: FormEvent<HTMLFormElement>) => {
      ev.preventDefault();
      const el = ev.currentTarget;
      void run(async () => {
        await fn(new FormData(el));
        el.reset();
      }, message);
    };
  }
  return {
    busy,
    run,
    form,
    show: S,
    ask: (label: string, go: () => Promise<unknown>) => C({ label, go }),
    feedback: (
      <>
        {error && <p role="alert">{error}</p>}
        {ok && <p role="status">{ok}</p>}
        {secret && (
          <Modal title="Save this private value" close={() => S("")}>
            <p>Shown once. Store it securely before closing.</p>
            <code>{secret}</code>
            <CopyValue value={secret} />
          </Modal>
        )}
        {confirm && (
          <Modal title="Confirm change" close={() => C(undefined)}>
            <p>{confirm.label}</p>
            <button
              className="primary"
              disabled={busy}
              onClick={() => {
                C(undefined);
                void run(confirm.go, "Change saved.");
              }}
            >
              Confirm
            </button>
          </Modal>
        )}
      </>
    ),
  };
}
