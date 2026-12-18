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
            fileInfo.innerHTML = name.length > 20 ? name.substr(name.length - 20) : name;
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

    // Points the camera at the whole model (models differ in height)
    function fitCamera(model){
        let c = model.coords;
        let min = [Infinity, Infinity, Infinity], max = [-Infinity, -Infinity, -Infinity];
        for (let i = 0; i < c.length; i++) {
            min[i % 3] = Math.min(min[i % 3], c[i]);
            max[i % 3] = Math.max(max[i % 3], c[i]);
        }
        let cx = (min[0] + max[0]) / 2, cy = (min[1] + max[1]) / 2, cz = (min[2] + max[2]) / 2;
        let height = Math.max(max[1] - min[1], max[0] - min[0]);
        // vertical field of view 50 degrees, 10 % margin
        let distance = 1.1 * height / 2 / Math.tan(25 * Math.PI / 180);
        viewAnimation.controls.target.set(cx * scaling, cy * scaling, cz * scaling);
        viewAnimation.camera.position.set(cx * scaling, cy * scaling, (cz + distance) * scaling);
        viewAnimation.camera.lookAt(cx * scaling, cy * scaling, cz * scaling);
        viewAnimation.controls.update();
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
                    csvLoader.isParsingDone = false;
                    csvLoader.loadcsv(url, function (results) {
                        datamodel.loadData(results)
                    }, csvLoader);
                    document.querySelector('.file-info').innerHTML = "<a href=\"" + url + "\">" + url.split("/").pop() + "</a>";
                }
            });
        })(0);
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
        if (event.keyCode === 38) {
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