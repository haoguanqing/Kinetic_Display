import {
  BoxGeometry,
  Color,
  CylinderGeometry,
  DirectionalLight,
  HemisphereLight,
  InstancedMesh,
  MathUtils,
  Mesh,
  MeshStandardMaterial,
  Object3D,
  PCFSoftShadowMap,
  PerspectiveCamera,
  Raycaster,
  Scene,
  Vector2,
  Vector3,
  WebGLRenderer,
} from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { clipping, fitDistance, sceneRadius } from "./framing";

/** Physical layout in millimetres. Both are placeholders until the real kit is measured (guide §2). */
export interface Layout {
  spacing: number;
  travel: number;
}

const BASE_THICKNESS = 6;
const STEM_AT_REST = 12; // stem showing above the base when fully retracted
const STEM_RADIUS = 1.5;
const HEAD_THICKNESS = 4;
const HEAD_FILL = 0.86; // head width as a fraction of the spacing
const FOV = 40;
const HEAD_COLOR = new Color(0xeeeae2);
const SELECTED_COLOR = new Color(0xff8a3d);

/**
 * Three.js view of the grid. Column 0 is on the viewer's left and row 0 is the far (top) row;
 * height 0 is fully retracted. It shows the heights it is given and nothing else.
 */
export class GridView {
  rows = 0;
  cols = 0;
  private layout: Layout;
  private leftInset = 0;
  private heights: number[] = [];
  private selected: number | null = null;
  private readonly renderer = new WebGLRenderer({ antialias: true });
  private readonly scene = new Scene();
  private readonly camera = new PerspectiveCamera(FOV); // clipping planes come from updateClipping()
  private readonly controls: OrbitControls;
  private readonly light = new DirectionalLight(0xffffff, 2.5);
  private readonly base = new Mesh(new BoxGeometry(1, 1, 1), new MeshStandardMaterial({ color: 0x2a2a2e }));
  private readonly headGeometry = new BoxGeometry(1, 1, 1);
  private readonly stemGeometry = new CylinderGeometry(1, 1, 1, 12).translate(0, 0.5, 0);
  private readonly headMaterial = new MeshStandardMaterial({ roughness: 0.55 });
  private readonly stemMaterial = new MeshStandardMaterial({ color: 0x9a9a9a, metalness: 0.3, roughness: 0.5 });
  private heads: InstancedMesh | null = null;
  private stems: InstancedMesh | null = null;
  private readonly dummy = new Object3D();
  private readonly raycaster = new Raycaster();

  constructor(container: HTMLElement, layout: Layout) {
    this.layout = layout;
    this.renderer.setPixelRatio(window.devicePixelRatio);
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = PCFSoftShadowMap;
    container.appendChild(this.renderer.domElement);

    this.scene.background = new Color(0x18181b);
    this.scene.add(new HemisphereLight(0xffffff, 0x303034, 0.8));
    this.light.castShadow = true;
    this.light.shadow.mapSize.set(2048, 2048);
    this.scene.add(this.light, this.light.target);
    this.base.receiveShadow = true;
    this.scene.add(this.base);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    window.addEventListener("resize", () => this.resize());
    this.resize();
    this.renderer.setAnimationLoop(() => {
      this.controls.update();
      this.renderer.render(this.scene, this.camera);
    });
  }

  get canvas(): HTMLCanvasElement {
    return this.renderer.domElement;
  }

  /** Rebuild for a new grid size. Clears the selection and resets the camera. */
  setGrid(rows: number, cols: number): void {
    for (const mesh of [this.heads, this.stems]) {
      if (mesh) {
        this.scene.remove(mesh);
        mesh.dispose();
      }
    }
    const count = rows * cols;
    this.rows = rows;
    this.cols = cols;
    this.heights = new Array<number>(count).fill(0.5);
    this.selected = null;
    this.heads = new InstancedMesh(this.headGeometry, this.headMaterial, count);
    this.stems = new InstancedMesh(this.stemGeometry, this.stemMaterial, count);
    for (const mesh of [this.heads, this.stems]) {
      mesh.castShadow = true;
      mesh.receiveShadow = true;
      this.scene.add(mesh);
    }
    this.updateColors();
    this.layoutScene();
    this.view3d();
  }

  setHeights(heights: number[]): void {
    this.heights = heights;
    this.updateInstances();
  }

  setLayout(layout: Layout): void {
    this.layout = layout;
    this.layoutScene();
  }

  select(index: number | null): void {
    this.selected = index;
    this.updateColors();
  }

  /** Width in pixels covered on the left (by the control panel); the view centres on the rest. */
  setLeftInset(pixels: number): void {
    this.leftInset = pixels;
    this.resize();
  }

  /** Row-major index of the head under a point on the canvas, or null. */
  pick(clientX: number, clientY: number): number | null {
    if (!this.heads) return null;
    const rect = this.canvas.getBoundingClientRect();
    const pointer = new Vector2(
      ((clientX - rect.left) / rect.width) * 2 - 1,
      -((clientY - rect.top) / rect.height) * 2 + 1,
    );
    this.heads.computeBoundingSphere(); // the heads move every frame
    this.raycaster.setFromCamera(pointer, this.camera);
    return this.raycaster.intersectObject(this.heads)[0]?.instanceId ?? null;
  }

  /** Look down at the whole grid from the front right, far enough back that it all fits. */
  view3d(): void {
    const distance = fitDistance(this.sceneRadius(), FOV, this.freeAspect());
    const offset = new Vector3(0.3, 0.7, 1).normalize().multiplyScalar(distance);
    this.placeCamera(offset.x, this.midHeight() + offset.y, offset.z);
  }

  /** Look at the front row from the front, level with mid-travel, so the height profile is easy to read. */
  viewSide(): void {
    const width = (this.cols + 1) * this.layout.spacing;
    const halfFov = Math.tan(MathUtils.degToRad(FOV / 2));
    const distance = (width / 2 / (halfFov * this.freeAspect())) * 1.1;
    this.placeCamera(0, this.midHeight(), distance + (this.rows * this.layout.spacing) / 2);
  }

  private midHeight(): number {
    return STEM_AT_REST + this.layout.travel / 2;
  }

  private sceneRadius(): number {
    const { spacing, travel } = this.layout;
    const height = BASE_THICKNESS + STEM_AT_REST + travel + HEAD_THICKNESS;
    return sceneRadius((this.cols + 1) * spacing, (this.rows + 1) * spacing, height);
  }

  private placeCamera(x: number, y: number, z: number): void {
    this.camera.position.set(x, y, z);
    this.controls.target.set(0, this.midHeight(), 0);
    this.updateClipping(); // first: controls.update() clamps the camera to the zoom-out limit
    this.controls.update();
  }

  /** Fit the clipping planes and zoom-out limit to the scene size and the camera's distance from it. */
  private updateClipping(): void {
    const distance = this.camera.position.distanceTo(this.controls.target);
    const { near, far, maxDistance } = clipping(this.sceneRadius(), distance);
    this.camera.near = near;
    this.camera.far = far;
    this.camera.updateProjectionMatrix();
    this.controls.maxDistance = maxDistance;
  }

  private layoutScene(): void {
    const { spacing, travel } = this.layout;
    const width = (this.cols + 1) * spacing;
    const depth = (this.rows + 1) * spacing;
    this.base.scale.set(width, BASE_THICKNESS, depth);
    this.base.position.set(0, -BASE_THICKNESS / 2, 0);

    // A low light from the left rakes across the heads, so relief shows as shadow.
    const reach = Math.max(width, depth);
    this.light.position.set(-reach * 0.9, reach * 0.35 + travel, reach * 0.4);
    const shadow = this.light.shadow.camera;
    shadow.left = shadow.bottom = -reach;
    shadow.right = shadow.top = reach;
    shadow.near = 1;
    shadow.far = reach * 4;
    shadow.updateProjectionMatrix();
    this.updateClipping(); // spacing and travel change the scene size
    this.updateInstances();
  }

  private updateInstances(): void {
    if (!this.heads || !this.stems) return;
    const { spacing, travel } = this.layout;
    const headWidth = spacing * HEAD_FILL;
    for (let row = 0; row < this.rows; row++) {
      for (let col = 0; col < this.cols; col++) {
        const i = row * this.cols + col;
        const x = (col - (this.cols - 1) / 2) * spacing;
        const z = (row - (this.rows - 1) / 2) * spacing;
        const top = STEM_AT_REST + (this.heights[i] ?? 0.5) * travel;
        this.dummy.position.set(x, 0, z);
        this.dummy.scale.set(STEM_RADIUS, top, STEM_RADIUS);
        this.dummy.updateMatrix();
        this.stems.setMatrixAt(i, this.dummy.matrix);
        this.dummy.position.set(x, top + HEAD_THICKNESS / 2, z);
        this.dummy.scale.set(headWidth, HEAD_THICKNESS, headWidth);
        this.dummy.updateMatrix();
        this.heads.setMatrixAt(i, this.dummy.matrix);
      }
    }
    this.stems.instanceMatrix.needsUpdate = true;
    this.heads.instanceMatrix.needsUpdate = true;
  }

  private updateColors(): void {
    if (!this.heads) return;
    for (let i = 0; i < this.heads.count; i++) {
      this.heads.setColorAt(i, i === this.selected ? SELECTED_COLOR : HEAD_COLOR);
    }
    if (this.heads.instanceColor) this.heads.instanceColor.needsUpdate = true;
  }

  private inset(): number {
    return Math.min(this.leftInset, window.innerWidth / 2);
  }

  /** Aspect ratio of the part of the window the panel doesn't cover. */
  private freeAspect(): number {
    return (window.innerWidth - this.inset()) / window.innerHeight;
  }

  private resize(): void {
    const width = window.innerWidth;
    const height = window.innerHeight;
    this.renderer.setSize(width, height);
    // Render the left part of a wider virtual view, so its centre lands mid-way across the free area.
    const fullWidth = width + this.inset();
    this.camera.aspect = fullWidth / height;
    this.camera.setViewOffset(fullWidth, height, 0, 0, width, height);
    this.camera.updateProjectionMatrix();
  }
}
