"use client";

import { useEffect, useRef, useState } from "react";
import viewerLibrary from "@/lib/viewer-integrity.json";

type AtomPick = {
  kind: "residue" | "ligand";
  resn?: string;
  resi?: number;
  chain?: string;
  note: string;
};

type Props = {
  pdbId: string | null;
  ligandIds: string[];
  onPick: (pick: AtomPick | null) => void;
};

declare global {
  interface Window {
    $3Dmol?: {
      createViewer: (element: HTMLElement, config: { backgroundColor: string }) => Viewer;
      download: (query: string, viewer: Viewer, options: object, callback: () => void) => void;
      SurfaceType: { VDW: number };
    };
  }
}

type Viewer = {
  setStyle: (selector: object, style: object) => void;
  addSurface: (type: number, style: object) => void;
  removeAllSurfaces: () => void;
  zoomTo: () => void;
  render: () => void;
  clear: () => void;
  spin: (on: boolean | string) => void;
  setClickable: (selector: object, clickable: boolean, callback: (atom: Atom) => void) => void;
};

type Atom = { resn?: string; resi?: number; chain?: string };

export function MoleculeViewer({ pdbId, ligandIds, onPick }: Props) {
  const host = useRef<HTMLDivElement>(null);
  const viewer = useRef<Viewer | null>(null);
  const [mode, setMode] = useState<"cartoon" | "stick" | "sphere" | "line">("cartoon");
  const [surface, setSurface] = useState(false);
  const [spinning, setSpinning] = useState(false);
  const [status, setStatus] = useState("Waiting for a verified structure.");
  const [scriptReady, setScriptReady] = useState(false);
  // The download callback runs later; it must use the current style choices.
  const styleRef = useRef<(current: Viewer) => void>(() => {});

  useEffect(() => {
    if (window.$3Dmol) {
      setScriptReady(true);
      return;
    }
    // Fail closed: third-party code runs only if it matches the recorded hash.
    if (!viewerLibrary.integrity) {
      setStatus("The 3D viewer is off until its integrity hash is recorded. Run: npm run viewer:hash");
      return;
    }
    const script = document.createElement("script");
    script.src = viewerLibrary.src;
    script.integrity = viewerLibrary.integrity;
    script.crossOrigin = "anonymous";
    script.async = true;
    script.onload = () => setScriptReady(true);
    script.onerror = () => setStatus("The molecular viewer library failed to load.");
    document.body.appendChild(script);
  }, []);

  useEffect(() => {
    if (!scriptReady || !host.current || !window.$3Dmol) return;
    if (!viewer.current) {
      viewer.current = window.$3Dmol.createViewer(host.current, { backgroundColor: "#0b1220" });
    }
    const current = viewer.current;
    current.clear();
    current.removeAllSurfaces();
    onPick(null);
    if (!pdbId) {
      setStatus("Enter a gene symbol, then resolve a structure.");
      current.render();
      return;
    }
    setStatus(`Loading PDB ${pdbId}…`);
    let replaced = false;
    window.$3Dmol.download(`pdb:${pdbId}`, current, {}, () => {
      if (replaced) return;
      styleRef.current(current);
      current.setClickable({}, true, (atom) => {
        const ligand = ligandIds.includes(String(atom.resn || "").toUpperCase());
        onPick({
          kind: ligand ? "ligand" : "residue",
          resn: atom.resn,
          resi: atom.resi,
          chain: atom.chain,
          note: ligand
            ? "This identifier is recorded as a ligand in the deposited entry. Binding beyond that record is not claimed."
            : "Selected from the loaded coordinates. Functional importance is not inferred from the click.",
        });
      });
      current.zoomTo();
      current.render();
      setStatus(`Showing PDB ${pdbId}.`);
    });
    return () => {
      replaced = true;
    };
  }, [scriptReady, pdbId]);

  function applyStyle(current: Viewer) {
    current.removeAllSurfaces();
    const style =
      mode === "cartoon"
        ? { cartoon: { color: "spectrum" } }
        : mode === "stick"
          ? { stick: {} }
          : mode === "sphere"
            ? { sphere: { scale: 0.3 } }
            : { line: {} };
    current.setStyle({}, style);
    ligandIds.forEach((ligand) => {
      current.setStyle({ resn: ligand }, { stick: { colorscheme: "greenCarbon" } });
    });
    if (surface && window.$3Dmol) {
      current.addSurface(window.$3Dmol.SurfaceType.VDW, { opacity: 0.55, color: "white" });
    }
    current.render();
  }

  styleRef.current = applyStyle;

  useEffect(() => {
    if (viewer.current && pdbId) applyStyle(viewer.current);
  }, [mode, surface, ligandIds.join("|")]);

  return (
    <div className="rounded-2xl border border-line bg-[#0b1220]">
      <div className="flex flex-wrap gap-2 border-b border-line p-3 text-xs">
        {(["cartoon", "stick", "sphere", "line"] as const).map((item) => (
          <button key={item} className={`rounded-full px-3 py-1 ${mode === item ? "bg-tide text-ink" : "bg-white/5"}`} onClick={() => setMode(item)}>
            {item}
          </button>
        ))}
        <button className="rounded-full bg-white/5 px-3 py-1" onClick={() => setSurface((value) => !value)}>
          {surface ? "Hide surface" : "Surface"}
        </button>
        <button
          className="rounded-full bg-white/5 px-3 py-1"
          onClick={() => {
            if (!viewer.current) return;
            const next = !spinning;
            viewer.current.spin(next);
            setSpinning(next);
          }}
        >
          {spinning ? "Stop spin" : "Spin"}
        </button>
        <button className="rounded-full bg-white/5 px-3 py-1" onClick={() => { viewer.current?.zoomTo(); viewer.current?.render(); }}>
          Reset camera
        </button>
        <button className="rounded-full bg-white/5 px-3 py-1" onClick={() => host.current?.requestFullscreen?.()}>
          Full screen
        </button>
      </div>
      <div ref={host} className="h-[460px] w-full" />
      <p className="border-t border-line px-3 py-2 text-xs text-slate-400">{status}</p>
    </div>
  );
}
