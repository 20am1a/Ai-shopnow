import { useEffect, useRef, useState } from "react";
import { Box, Pause, Play, RotateCcw, ZoomIn, ZoomOut } from "lucide-react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { GLTFLoader } from "three/examples/jsm/loaders/GLTFLoader.js";

export type ViewerPresetAngle = "front" | "side" | "back" | "top" | "reset";

interface ProductViewer3DProps {
  modelUrl: string;
  productTitle: string;
  autoRotate?: boolean;
  onToggleAutoRotate?: (next: boolean) => void;
  presetSignal?: { preset: ViewerPresetAngle; nonce: number } | null;
  zoomSignal?: { direction: "in" | "out"; nonce: number } | null;
}

export function ProductViewer3D({
  modelUrl,
  productTitle,
  autoRotate = true,
  onToggleAutoRotate,
  presetSignal,
  zoomSignal,
}: ProductViewer3DProps) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const cameraRef = useRef<THREE.PerspectiveCamera | null>(null);
  const controlsRef = useRef<OrbitControls | null>(null);
  const fitDistanceRef = useRef<number>(3.0);
  const autoRotateRef = useRef<boolean>(autoRotate);

  const [localAutoRotate, setLocalAutoRotate] = useState(autoRotate);
  const [loadProgress, setLoadProgress] = useState<number>(0);
  const [loaded, setLoaded] = useState(false);
  const [loadError, setLoadError] = useState<string | null>(null);

  useEffect(() => {
    setLocalAutoRotate(autoRotate);
    autoRotateRef.current = autoRotate;
    if (controlsRef.current) {
      controlsRef.current.autoRotate = autoRotate;
    }
  }, [autoRotate]);

  function applyCameraPreset(preset: ViewerPresetAngle) {
    const cam = cameraRef.current;
    const ctrl = controlsRef.current;
    if (!cam || !ctrl) return;
    const dist = fitDistanceRef.current;
    if (preset === "front" || preset === "reset") {
      cam.position.set(0, dist * 0.28, dist);
    } else if (preset === "side") {
      cam.position.set(dist, dist * 0.24, 0.01);
    } else if (preset === "back") {
      cam.position.set(0, dist * 0.28, -dist);
    } else if (preset === "top") {
      cam.position.set(0, dist * 1.12, dist * 0.2);
    }
    ctrl.target.set(0, 0, 0);
    ctrl.update();
  }

  function applyZoom(factor: number) {
    const cam = cameraRef.current;
    const ctrl = controlsRef.current;
    if (!cam || !ctrl) return;
    const offset = cam.position.clone().sub(ctrl.target);
    const nextDist = Math.max(
      fitDistanceRef.current * 0.45,
      Math.min(fitDistanceRef.current * 2.6, offset.length() * factor),
    );
    offset.setLength(nextDist);
    cam.position.copy(ctrl.target).add(offset);
    ctrl.update();
  }

  useEffect(() => {
    if (presetSignal) {
      applyCameraPreset(presetSignal.preset);
    }
  }, [presetSignal]);

  useEffect(() => {
    if (zoomSignal) {
      applyZoom(zoomSignal.direction === "in" ? 0.78 : 1.25);
    }
  }, [zoomSignal]);

  useEffect(() => {
    const container = mountRef.current;
    if (!container) return;

    setLoaded(false);
    setLoadError(null);
    setLoadProgress(0);

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({
        antialias: true,
        alpha: true,
        powerPreference: "high-performance",
      });
    } catch {
      setLoadError("3D WebGL preview is unavailable on this browser.");
      return;
    }

    const width = Math.max(container.clientWidth, 300);
    const height = Math.max(container.clientHeight, 340);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(width, height);
    renderer.outputColorSpace = THREE.SRGBColorSpace;
    renderer.toneMapping = THREE.ACESFilmicToneMapping;
    renderer.toneMappingExposure = 1.15;

    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color("#f8fafc");

    const camera = new THREE.PerspectiveCamera(42, width / height, 0.05, 100);
    camera.position.set(0, 0.9, 3.0);
    cameraRef.current = camera;

    const hemi = new THREE.HemisphereLight(0xffffff, 0xcbd5e1, 1.35);
    scene.add(hemi);

    const keyLight = new THREE.DirectionalLight(0xffffff, 1.85);
    keyLight.position.set(3.5, 5.2, 4.2);
    scene.add(keyLight);

    const rimLight = new THREE.DirectionalLight(0xe0f2fe, 0.95);
    rimLight.position.set(-4.0, 2.5, -3.5);
    scene.add(rimLight);

    const floorGeo = new THREE.CircleGeometry(1.45, 48);
    const floorMat = new THREE.MeshBasicMaterial({
      color: 0xe2e8f0,
      transparent: true,
      opacity: 0.55,
    });
    const floorMesh = new THREE.Mesh(floorGeo, floorMat);
    floorMesh.rotation.x = -Math.PI / 2;
    floorMesh.position.y = -0.92;
    scene.add(floorMesh);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.08;
    controls.enablePan = false;
    controls.autoRotate = autoRotateRef.current;
    controls.autoRotateSpeed = 1.8;
    controlsRef.current = controls;

    let disposed = false;
    let loadedRoot: THREE.Object3D | null = null;
    const loader = new GLTFLoader();

    loader.load(
      modelUrl,
      (gltf) => {
        if (disposed) return;
        const root = gltf.scene;
        const box = new THREE.Box3().setFromObject(root);
        const size = new THREE.Vector3();
        const center = new THREE.Vector3();
        box.getSize(size);
        box.getCenter(center);

        const maxAxis = Math.max(size.x, size.y, size.z) || 1;
        const normalizeScale = 1.8 / maxAxis;
        root.scale.setScalar(normalizeScale);

        const scaledBox = new THREE.Box3().setFromObject(root);
        const scaledCenter = new THREE.Vector3();
        const scaledSize = new THREE.Vector3();
        scaledBox.getCenter(scaledCenter);
        scaledBox.getSize(scaledSize);

        root.position.x -= scaledCenter.x;
        root.position.y -= scaledCenter.y;
        root.position.z -= scaledCenter.z;
        floorMesh.position.y = -scaledSize.y / 2 - 0.08;

        scene.add(root);
        loadedRoot = root;

        const fovRad = (camera.fov * Math.PI) / 180;
        const dist = Math.max(2.3, (Math.max(scaledSize.x, scaledSize.y) / 2 / Math.tan(fovRad / 2)) * 1.45);
        fitDistanceRef.current = dist;
        controls.minDistance = dist * 0.45;
        controls.maxDistance = dist * 2.6;
        camera.position.set(dist * 0.35, dist * 0.28, dist);
        controls.target.set(0, 0, 0);
        controls.update();
        setLoaded(true);
      },
      (progress) => {
        if (disposed) return;
        if (progress.total > 0) {
          setLoadProgress(Math.min(99, Math.round((progress.loaded / progress.total) * 100)));
        }
      },
      () => {
        if (disposed) return;
        setLoadError("Unable to load 3D model file. Switch to Photos to inspect the product.");
      },
    );

    let rafId = 0;
    const animate = () => {
      if (disposed) return;
      rafId = window.requestAnimationFrame(animate);
      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    const handleResize = () => {
      if (!container || disposed) return;
      const w = Math.max(container.clientWidth, 300);
      const h = Math.max(container.clientHeight, 340);
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", handleResize);

    return () => {
      disposed = true;
      window.removeEventListener("resize", handleResize);
      window.cancelAnimationFrame(rafId);
      controls.dispose();
      floorGeo.dispose();
      floorMat.dispose();
      if (loadedRoot) {
        loadedRoot.traverse((child) => {
          if (child instanceof THREE.Mesh) {
            child.geometry.dispose();
            const mats = Array.isArray(child.material) ? child.material : [child.material];
            mats.forEach((m) => m.dispose());
          }
        });
      }
      renderer.dispose();
      cameraRef.current = null;
      controlsRef.current = null;
    };
  }, [modelUrl]);

  function handleToggleSpin() {
    const next = !localAutoRotate;
    setLocalAutoRotate(next);
    autoRotateRef.current = next;
    if (controlsRef.current) {
      controlsRef.current.autoRotate = next;
    }
    onToggleAutoRotate?.(next);
  }

  return (
    <div className="viewer3d-card">
      <div className="viewer3d-stage" aria-label={`Interactive 3D viewer for ${productTitle}`}>
        <div className="viewer3d-badge">
          <Box size={13} />
          <span>Interactive 3D Model (.glb) · Drag 360°</span>
        </div>

        <div ref={mountRef} className="viewer3d-canvas" />

        {!loaded && !loadError && (
          <div className="viewer3d-overlay">
            <div className="viewer3d-spinner" />
            <span>Loading 3D Model{loadProgress > 0 ? ` (${loadProgress}%)` : "..."}</span>
          </div>
        )}

        {loadError && (
          <div className="viewer3d-overlay viewer3d-overlay--error">
            <span>{loadError}</span>
          </div>
        )}
      </div>

      <div className="viewer3d-controls">
        <div className="viewer3d-presets" aria-label="Camera angles">
          {(["front", "side", "back", "top"] as const).map((angle) => (
            <button
              key={angle}
              type="button"
              className="chip-btn"
              onClick={() => applyCameraPreset(angle)}
            >
              {angle.charAt(0).toUpperCase() + angle.slice(1)}
            </button>
          ))}
        </div>

        <div className="viewer3d-tools">
          <button
            type="button"
            className="icon-chip-btn"
            onClick={() => applyZoom(0.8)}
            title="Zoom in"
            aria-label="Zoom in 3D view"
          >
            <ZoomIn size={14} />
          </button>
          <button
            type="button"
            className="icon-chip-btn"
            onClick={() => applyZoom(1.25)}
            title="Zoom out"
            aria-label="Zoom out 3D view"
          >
            <ZoomOut size={14} />
          </button>
          <button
            type="button"
            className={`chip-btn${localAutoRotate ? " chip-btn--active" : ""}`}
            onClick={handleToggleSpin}
          >
            {localAutoRotate ? <Pause size={13} /> : <Play size={13} />}
            <span>{localAutoRotate ? "Pause 360°" : "Auto-Rotate"}</span>
          </button>
          <button
            type="button"
            className="chip-btn"
            onClick={() => applyCameraPreset("reset")}
            title="Reset angle"
          >
            <RotateCcw size={13} /> Reset
          </button>
        </div>
      </div>
    </div>
  );
}
