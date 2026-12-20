import { Color, PerspectiveCamera, Scene, WebGLRenderer } from "three";

// Placeholder until M2: an empty scene, which proves the Three.js build works on both OSes.
const renderer = new WebGLRenderer({ antialias: true });
renderer.setSize(window.innerWidth, window.innerHeight);
document.body.appendChild(renderer.domElement);

const scene = new Scene();
scene.background = new Color(0x202020);
const camera = new PerspectiveCamera(50, window.innerWidth / window.innerHeight, 0.1, 100);

renderer.render(scene, camera);
