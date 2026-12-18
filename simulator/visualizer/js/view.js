// Object, that contains all functions for the three.js animations
function ViewAnimation(scaling){
    // if WebGL isn't supported, write error message
    if (WEBGL.isWebGLAvailable() === false) {
        document.body.appendChild(WEBGL.getWebGLErrorMessage());
    }
    // Set up Three.js
    this.scene = new THREE.Scene();
    this.scene.background = new THREE.Color(0xaaaaaa);
    this.renderer = new THREE.WebGLRenderer({antialias: true});
    this.renderer.setSize(window.innerWidth, window.innerHeight);
    this.renderer.setPixelRatio( window.devicePixelRatio );
    let body = document.querySelector('#anim');
    body.appendChild(this.renderer.domElement);
    // Positioning of the camera
    this.camera = new THREE.PerspectiveCamera(50, window.innerWidth / window.innerHeight, 1, 100000 * scaling);
    this.camera.position.set(50 , 0, 180 * scaling);
    this.camera.lookAt(0, 0, 0);
    // add Mouse controls
    this.controls = new THREE.TrackballControls(this.camera, this.renderer.domElement);
    this.controls.target.set(0, -38 * scaling, 0);
    this.controls.update();
    // Zoom: factor < 1 moves the camera towards the target
    this.zoom = function (factor) {
        let offset = this.camera.position.clone().sub(this.controls.target);
        this.camera.position.copy(this.controls.target).add(offset.multiplyScalar(factor));
        this.controls.update();
    };
    // Moves camera and target in screen directions by 15 % of the distance;
    // dx = 1 shows what is to the right, dy = 1 shows what is above
    this.pan = function (dx, dy) {
        let offset = this.camera.position.clone().sub(this.controls.target);
        let step = 0.15 * offset.length();
        let forward = offset.clone().negate().normalize();
        let right = new THREE.Vector3().crossVectors(forward, this.camera.up).normalize();
        let up = new THREE.Vector3().crossVectors(right, forward).normalize();
        let move = right.multiplyScalar(dx * step).add(up.multiplyScalar(dy * step));
        this.camera.position.add(move);
        this.controls.target.add(move);
        this.controls.update();
    };
    // Update on Window Resize
    this.onWindowResize = function () {
        this.camera.aspect = window.innerWidth / window.innerHeight;
        this.camera.updateProjectionMatrix();
        this.renderer.setSize(window.innerWidth, window.innerHeight);
    };
    // placeholder function for custom Update Function that has to be called on every update
    this.updateData = function () {
        console.log("Overwrite with custom Update Function here!")
    };
    // Render Function that renders the view
    this.render = function () {
        this.updateData();
        this.renderer.render(this.scene, this.camera);
    };
    // Animation that triggers the renderer
    this.animate = function (viewAnimation) {
        requestAnimationFrame(function () {viewAnimation.animate(viewAnimation)});
        this.controls.update(); // only required if controls.enableDamping = true, or if controls.autoRotate = true
        this.render();
    };
    // Getter Function to add something to the view
    this.getScene= function (){
        return this.scene;
    };
}
// Class to draw the vessel model as line segments
// (MEHLISSA: models are exchangeable and coloured by vessel group)
function ViewVasculature(viewAnimation){
    this.line = null;
    this.scale = 1;
    this.vertices = [];
    this.colors = [];
    this.model = null;
    this.visibility = "4";
    this.setScale = function(scale){
        this.scale = scale;
    };
    // Adds a line into the view (used to build a vasculature)
    this.addLine = function(x, y, z, x2, y2, z2, color) {
        this.vertices.push( x* this.scale,  y* this.scale, z* this.scale);
        this.vertices.push(x2* this.scale,  y2* this.scale, z2* this.scale);
        let c = color || new THREE.Color(0xffffff);
        this.colors.push(c.r, c.g, c.b, c.r, c.g, c.b);
    };
    // Replaces the displayed model. model: object as written by
    // evaluation/bvsvis_models.py (coords, groups); groups: BVSVIS_GROUPS
    this.setModel = function(model, groups){
        this.model = model;
        this.vertices = [];
        this.colors = [];
        let palette = groups.map(function (g) {return new THREE.Color(g.color);});
        for (let i = 0; i < model.count; i++) {
            let c = model.coords;
            let o = 6 * i;
            this.addLine(c[o], c[o + 1], c[o + 2], c[o + 3], c[o + 4], c[o + 5],
                palette[model.groups[i]]);
        }
        this.initVasculature();
    };
    // Build the vasculature (removes a previously shown model)
    this.initVasculature = function () {
        if (this.line !== null) {
            viewAnimation.getScene().remove(this.line);
            this.line.geometry.dispose();
            this.line.material.dispose();
        }
        let geometry = new THREE.BufferGeometry();
        geometry.addAttribute( 'position', new THREE.Float32BufferAttribute( this.vertices, 3 ) );
        geometry.addAttribute( 'color', new THREE.Float32BufferAttribute( this.colors, 3 ) );
        geometry.computeBoundingSphere();
        this.line = new THREE.LineSegments(geometry, this.makeMaterial(this.visibility));
        viewAnimation.getScene().add(this.line);
    };
    // 0 hidden, 1-4 coloured with increasing opacity, 5 all white
    this.makeMaterial = function (visibility) {
        let opacity = {"0": 0, "1": 0.25, "2": 0.5, "3": 0.75, "4": 1}[visibility];
        if (opacity === undefined) {
            return new THREE.LineBasicMaterial({color: 0xffffff, transparent: true, opacity: 1});
        }
        return new THREE.LineBasicMaterial({vertexColors: THREE.VertexColors, transparent: true,
            opacity: opacity, visible: opacity > 0});
    };
    // Sets the visibility
    this.setVisibility = function (visibility){
        this.visibility = visibility;
        if (this.line !== null) {
            this.line.material.dispose();
            this.line.material = this.makeMaterial(visibility);
        }
    }
}
// Properties of the data visualisation
function ViewData(){
    this.geometry = new THREE.BufferGeometry();
    // describes material
    this.shader = new THREE.ShaderMaterial({
        vertexShader: document.getElementById('vertexshader').textContent,
        fragmentShader: document.getElementById('fragmentshader').textContent
    });
    this.particles = new THREE.Points(this.geometry, this.shader);
    // check if initial dataset is already processed
    this.isParticlesSet = function(){
        return typeof this.particles.geometry.attributes.position === 'undefined';
    };
    // set refresh flag
    this.setDatarefresh = function(){
        this.particles.geometry.attributes.position.needsUpdate = true;
        this.particles.geometry.attributes.vertColor.needsUpdate = true;
    };
    // insert a new dataset to display
    this.insertNewData = function(positions,colors){
        this.geometry.removeAttribute('position');
        this.geometry.removeAttribute('vertColor');
        this.geometry.addAttribute('position', new THREE.Float32BufferAttribute(positions, 3));
        this.geometry.addAttribute('vertColor', new THREE.Float32BufferAttribute(colors, 3));
        this.geometry.computeBoundingSphere();
        this.geometry.frustumCulled = false;
    };
    // get a three.js color from percentage
    this.getThreeColor = function(col){
        let hsl = this.heatmapColorForfValue(col);
        let color = new THREE.Color();
        color.setHSL(hsl[0], hsl[1], hsl[2]);
        return color;
    };
    // gets percentage and returns hsl color value
    // return "hsl(" + h + ", 100%, 50%)";
    this.heatmapColorForfValue = function(value){
        return [(value > 1) ? 1 : (1.0 - value) * 240 / 360, 1, 0.5];
    };
}