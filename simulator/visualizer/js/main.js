$(document).ready(function () {
    // scaling of gui size
    const scaling = 10;
    // Animation Object
    let viewAnimation = new ViewAnimation(scaling);
    let viewVasculature = new ViewVasculature(viewAnimation);
    viewVasculature.setScale(scaling);
    let viewData = new ViewData();
    // CSV Management Object
    let csvLoader = new CsvLoader();
    // Datamodel
    let datamodel = new Datamodel(csvLoader, scaling, viewData);

    // Init function
    function init() {
        // set custom update function in refresh
        viewAnimation.updateData = function(){datamodel.updateData(datamodel);};
        // Load Vasculature
        setUpVasculature();
        setUpNavigation();
        // a "# bvsvis" header in a particle file can name the vessel model
        datamodel.onModelRequest = function (key) {
            if (BVSVIS_MODELS[key]) {
                showModel(key);
            } else {
                document.querySelector('#modelwarn').innerHTML =
                    "Particle file expects vessel model '" + key + "', which is not loaded.";
            }
        };
        // particle colours (raw files)
        document.getElementById('colorselect').addEventListener('change', function () {
            datamodel.setColorMode(this.value);
        });
        // Preload default file
        setUpExamples();
        preloadFileIfAvailable();
        // Set Up GUI Elements
        setUpSlider();
        setUpJqueryClicks(datamodel);
        // Add Points
        viewAnimation.getScene().add(viewData.particles);
        //  Change File
        setUpFileUpload();
        // Resize Window support
        window.addEventListener('resize',function(){viewAnimation.onWindowResize()}, false);
        // Key Listener
        window.addEventListener("keydown", function(event) { keylistener()});
    } // End Init

    // Set change listener on file upload and set logic to start automatically start upload
    function setUpFileUpload(){
        const uploadButton = document.querySelector('#upload');
        const fileInfo = document.querySelector('.file-info');
        const realInput = document.getElementById('datainput');
        uploadButton.addEventListener('click', (e) => {
            realInput.click();
        });
        realInput.addEventListener('change', () => {
            const name = realInput.value.split(/\\|\//).pop();
            fileInfo.textContent = name.length > 20 ? name.substr(name.length - 20) : name;
            if(csvLoader.isParserFree()){
                datamodel.clear();
                csvLoader.loadCsvFromFile(document.getElementById('datainput'),function (results){datamodel.loadData(results)}, csvLoader);
            }
        });
    }

    // Vessel model: chosen via ?model=<key> in the URL, the model selector or
    // an uploaded vessel CSV. Presets are registered by models/*.js.
    function setUpVasculature(){
        const select = document.getElementById('modelselect');
        Object.keys(BVSVIS_MODELS).forEach(function (key) {
            let option = document.createElement('option');
            option.value = key;
            option.text = BVSVIS_MODELS[key].label;
            select.appendChild(option);
        });
        let wanted = new URLSearchParams(window.location.search).get('model');
        showModel(BVSVIS_MODELS[wanted] ? wanted : 'old95');
        select.addEventListener('change', function () {showModel(select.value);});
        // own vessel CSV (8 or 9 columns, BVS/MEHLISSA format)
        const input = document.getElementById('modelinput');
        $('#modelupload').click(function () {input.click();});
        input.addEventListener('change', function () {
            let file = input.files[input.files.length - 1];
            Papa.parse(file, {
                delimiter: ",",
                skipEmptyLines: true,
                complete: function (results) {
                    try {
                        let model = modelFromCsvRows(results.data, file.name);
                        BVSVIS_MODELS[model.name] = model;
                        let option = document.createElement('option');
                        option.value = model.name;
                        option.text = model.label;
                        select.appendChild(option);
                        showModel(model.name);
                    } catch (e) {
                        alert(e.message);
                    }
                }
            });
        });
    }

    // Bounding box of a model in cm: {min: [x, y, z], max: [x, y, z]}
    function modelBounds(model){
        let c = model.coords;
        let min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
        for (let i = 0; i < c.length; i++) {
            min[i % 3] = Math.min(min[i % 3], c[i]);
            max[i % 3] = Math.max(max[i % 3], c[i]);
        }
        return {min: min, max: max};
    }

    // Points the camera from the front (+z) at a box in cm, so that the
    // box fills the view with a 10 % margin
    function fitBox(min, max){
        let cx = (min[0] + max[0]) / 2, cy = (min[1] + max[1]) / 2, cz = (min[2] + max[2]) / 2;
        let tanHalf = Math.tan(viewAnimation.camera.fov / 2 * Math.PI / 180);
        // the side panels cover part of the canvas: fit the box into the
        // free area between them and centre it there
        let W = window.innerWidth;
        let leftPx = panelWidth('nav'), rightPx = panelWidth('navpanel');
        let freeFraction = Math.max(0.3, (W - leftPx - rightPx) / W);
        let aspect = viewAnimation.camera.aspect * freeFraction;
        let h = max[1] - min[1], w = max[0] - min[0];
        let distance = 1.1 * Math.max(h / 2 / tanHalf, w / 2 / tanHalf / aspect);
        // horizontal shift of the free area's centre, in cm at the box plane
        let shiftPx = (leftPx - rightPx) / 2;
        let viewWidth = 2 * distance * tanHalf * viewAnimation.camera.aspect;
        let sx = -shiftPx / W * viewWidth;
        distance += (max[2] - min[2]) / 2;
        viewAnimation.camera.up.set(0, 1, 0);
        viewAnimation.controls.target.set((cx + sx) * scaling, cy * scaling, cz * scaling);
        viewAnimation.camera.position.set((cx + sx) * scaling, cy * scaling, (cz + distance) * scaling);
        viewAnimation.camera.lookAt((cx + sx) * scaling, cy * scaling, cz * scaling);
        viewAnimation.controls.update();
    }

    // Width in px a fixed panel takes from the canvas (0 if hidden)
    function panelWidth(id){
        let el = document.getElementById(id);
        if (el === null || el.offsetParent === null && getComputedStyle(el).position !== "fixed") {
            return 0;
        }
        let r = el.getBoundingClientRect();
        return r.width > 0 ? r.width + 20 : 0;
    }

    // Points the camera at the whole model (models differ in height)
    function fitCamera(model){
        let b = modelBounds(model);
        fitBox(b.min, b.max);
    }

    // Body regions as boxes relative to the model's bounding box. The
    // fractions of the body height (from the top) are rough proportions of a
    // standing adult, not segmented anatomy; both models have the heart at
    // the origin. x < 0 is the right body side (checked for the BP3D model:
    // liver and right kidney at x < 0).
    const REGIONS = [
        {key: "body", label: "Whole body"},
        {key: "head", label: "Head", top: 0, bottom: 0.14, x: "centre"},
        {key: "thorax", label: "Thorax", top: 0.13, bottom: 0.34, x: "centre"},
        {key: "heart", label: "Heart", heart: 10},
        {key: "abdomen", label: "Abdomen", top: 0.30, bottom: 0.48, x: "centre"},
        {key: "pelvis", label: "Pelvis", top: 0.45, bottom: 0.60, x: "centre"},
        {key: "armR", label: "Right arm", top: 0.14, bottom: 0.62, x: "right"},
        {key: "armL", label: "Left arm", top: 0.14, bottom: 0.62, x: "left"},
        {key: "legs", label: "Legs", top: 0.52, bottom: 1.0, x: "centre"},
    ];

    function regionBox(region, model){
        let b = modelBounds(model);
        if (region.key === "body") {
            return b;
        }
        if (region.heart !== undefined) {
            let r = region.heart;
            return {min: [-r, -r, -r], max: [r, r, r]};
        }
        let height = b.max[1] - b.min[1];
        let trunk = 0.12 * height; // half width of head and trunk
        let x0 = -trunk, x1 = trunk;
        if (region.x === "right") {
            x0 = b.min[0]; x1 = -trunk;
        } else if (region.x === "left") {
            x0 = trunk; x1 = b.max[0];
        }
        return {min: [x0, b.max[1] - region.bottom * height, b.min[2]],
                max: [x1, b.max[1] - region.top * height, b.max[2]]};
    }

    // Navigation panel: zoom, move, reset and body regions
    function setUpNavigation(){
        const panel = document.getElementById('regions');
        REGIONS.forEach(function (region) {
            let btn = document.createElement('a');
            btn.className = 'button navbutton';
            btn.id = 'region-' + region.key;
            btn.href = '#';
            btn.textContent = region.label;
            btn.addEventListener('click', function (e) {
                e.preventDefault();
                let box = regionBox(region, viewVasculature.model);
                fitBox(box.min, box.max);
            });
            panel.appendChild(btn);
        });
        const actions = {
            navzoomin: function () {viewAnimation.zoom(0.7);},
            navzoomout: function () {viewAnimation.zoom(1 / 0.7);},
            navup: function () {viewAnimation.pan(0, 1);},
            navdown: function () {viewAnimation.pan(0, -1);},
            navleft: function () {viewAnimation.pan(-1, 0);},
            navright: function () {viewAnimation.pan(1, 0);},
            navreset: function () {fitCamera(viewVasculature.model);},
        };
        Object.keys(actions).forEach(function (id) {
            document.getElementById(id).addEventListener('click', function (e) {
                e.preventDefault();
                actions[id]();
            });
        });
    }

    // Shows a registered model and its legend
    function showModel(key){
        let model = BVSVIS_MODELS[key];
        viewVasculature.setModel(model, BVSVIS_GROUPS);
        datamodel.setModel(model, BVSVIS_GROUPS);
        fitCamera(model);
        document.getElementById('modelselect').value = key;
        document.querySelector('#modelinfo').innerHTML = model.count + " vessels";
        let used = {};
        model.groups.forEach(function (g) {used[g] = true;});
        let legend = "";
        BVSVIS_GROUPS.forEach(function (g, i) {
            if (used[i]) {
                legend += '<span class="legenditem"><span class="swatch" style="background:'
                    + g.color + '"></span>' + g.label + '</span>';
            }
        });
        document.querySelector('#legend').innerHTML = legend;
    }

    // Builds a model from parsed CSV rows (ID,Kind,x1,y1,z1,x2,y2,z2[,...]).
    // Without a meta file the colour follows the kind: 0 artery, 1 vein, 2 organ.
    function modelFromCsvRows(rows, filename){
        const groupOfKind = {0: 0, 1: 1, 2: 10};
        let model = {name: "upload:" + filename, label: filename + " (upload)",
            source: filename, count: 0, coords: [], kinds: [], groups: []};
        for (let i = 0; i < rows.length; i++) {
            let r = rows[i];
            if (r.length < 8 || !/^\s*\d+\s*$/.test(r[0])) {
                continue; // header or comment line
            }
            let id = parseInt(r[0]);
            if (id !== model.count + 1) {
                throw new Error(filename + ": vessel IDs must be 1..N in order (found " + id + ")");
            }
            let kind = parseInt(r[1]);
            for (let k = 2; k < 8; k++) {
                let v = parseFloat(r[k]);
                if (isNaN(v)) {
                    throw new Error(filename + ": vessel " + id + " has no valid coordinates");
                }
                model.coords.push(v);
            }
            model.kinds.push(kind);
            model.groups.push(groupOfKind[kind] !== undefined ? groupOfKind[kind] : 10);
            model.count++;
        }
        if (model.count === 0) {
            throw new Error(filename + ": no vessels found");
        }
        return model;
    }

    // With a web server: load csv/csvNano.csv if present (as in BVS-Vis),
    // otherwise the BP3D example run. Not possible from file://.
    function preloadFileIfAvailable(){
        if (window.location.href.startsWith("file://")) {
            return;
        }
        // ?file=<url> (e.g. from the MEHLISSA GUI) is loaded instead
        const given = new URLSearchParams(window.location.search).get('file');
        const candidates = given ? [given]
            : ["csv/csvNano.csv", "examples/bp3d_1000p_120s.csv"];
        (function tryNext(i) {
            if (i >= candidates.length) {
                return;
            }
            let url = candidates[i];
            $.ajax({
                url: url,
                type: 'HEAD',
                async: true,
                error: function () {
                    tryNext(i + 1);
                },
                success: function () {
                    loadUrl(url);
                }
            });
        })(0);
    }

    // Loads a particle file from a URL (example runs, ?file=, csvNano.csv)
    function loadUrl(url){
        if (!csvLoader.isParserFree()) {
            return;
        }
        datamodel.clear();
        csvLoader.isParsingDone = false;
        csvLoader.loadcsv(url, function (results) {
            datamodel.loadData(results)
        }, csvLoader);
        // shown as text: the URL may come from the address bar
        let link = document.createElement('a');
        link.href = /^(https?:|\/|[\w.-]+\/)/.test(url) ? url : '#';
        link.textContent = url.split("/").pop();
        document.querySelector('.file-info').replaceChildren(link);
        let select = document.getElementById('exampleselect');
        if (select) {
            select.value = Array.from(select.options).some(function (o) {
                return o.value === url;}) ? url : "";
        }
    }

    // Example runs stored next to the visualizer (works on any web server,
    // e.g. GitHub Pages; browsers block it for pages opened via file://)
    function setUpExamples(){
        const select = document.getElementById('exampleselect');
        if (!select) {
            return;
        }
        if (window.location.href.startsWith("file://")) {
            select.disabled = true;
            document.getElementById('examplehint').textContent =
                " (needs a web server; use Change File)";
            return;
        }
        select.addEventListener('change', function () {
            if (select.value) {
                loadUrl(select.value);
            }
        });
        document.getElementById('datainput').addEventListener('change', function () {
            select.value = "";
        });
    }

    // Set up all slider default values and event listener for sliders
    function setUpSlider(){
        let slider = document.getElementById("speedslider");
        slider.oninput = function() {
            datamodel.setSpeedVal(this.value);
        };
        slider.value = 4;
        // Set Up Heat Slider
        let heatslider = document.getElementById("heatslider");
        heatslider.oninput = function() {
            datamodel.setHeatVal(this.value);
        };
        heatslider.value = 100;
        // Set Up View Slider
        let viewslider = document.getElementById("viewslider");
        viewslider.oninput = function() {
            viewVasculature.setVisibility(this.value);
        };
        viewslider.value = 4;
    }

    // Set up Next, previous, Custom Step and help button
    function setUpJqueryClicks(datamodel){
        // Buttons
        $("#next").click(function () {
            datamodel.nextStep(false);
        });
        $("#back").click(function () {
            datamodel.nextStep(true);
        });
        $("#openhelp").click(function () {
            $("#help").toggle();
        });
        $("#cstep").keyup(function(){
            datamodel.setStep($(this).val() - 1);
        });
    }

    // All Key Listener for Key Control
    function keylistener() {
        // speed up | speed down | next step | step back
        if (event.target && /^(INPUT|SELECT|TEXTAREA)$/.test(event.target.tagName) && event.target.type !== "range") {
            return; // typing a step number
        }
        if (event.key === "+" || event.key === "=") {
            viewAnimation.zoom(0.7);
        } else if (event.key === "-") {
            viewAnimation.zoom(1 / 0.7);
        } else if (event.key === "w" || event.key === "W") {
            viewAnimation.pan(0, 1);
        } else if (event.key === "s" || event.key === "S") {
            viewAnimation.pan(0, -1);
        } else if (event.key === "a" || event.key === "A") {
            viewAnimation.pan(-1, 0);
        } else if (event.key === "d" || event.key === "D") {
            viewAnimation.pan(1, 0);
        } else if (event.key === "0") {
            fitCamera(viewVasculature.model);
        } else if (event.keyCode === 38) {
            let slider = document.getElementById("speedslider");
            slider.value = datamodel.setSpeedVal(parseInt(slider.value) + 1);
        } else if (event.keyCode === 40) {
            let slider = document.getElementById("speedslider");
            slider.value = datamodel.setSpeedVal(parseInt(slider.value) - 1);
        } else if (event.keyCode === 39) {
            $("#openhelp").focus(); // fix for focus on slider would move with <- & ->
            datamodel.nextStep(false);
        } else if (event.keyCode === 37) {
            $("#openhelp").focus(); // fix for focus on slider would move with <- & ->
            datamodel.nextStep(true);
        }
    }

    // Start of JS
    init();
    viewAnimation.animate(viewAnimation);
})
;