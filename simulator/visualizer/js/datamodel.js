// This class contains the data model
//
// Supported particle files (one particle position per row, comma separated,
// grouped by time step):
//   BVS raw          id,x,y,z,t,vessel,stream                  (7 columns)
//   MEHLISSA raw     id,x,y,z,t,vessel,stream,... (12 columns, IDs from 0,
//                    t = 0 may list a particle twice)
//   heatmap          count,x,y,z,step      (5 columns, transformcsv.py)
// An optional first line "# bvsvis v2 mode=raw|heatmap model=<key> ..."
// (written by evaluation/bvsvis_export.py) states the mode and the vessel model.
// Without it, 5 columns mean heatmap and 6 or more columns mean raw.
function Datamodel(csvLoader, scaling, viewData){
    // if true, do initial setup
    this.init = true;
    // Heatmap mode on
    this.heatmap = false;
    // Contains parsed Data from the CSV
    this.data = [];
    // Simulation time (column 4) of every step in data
    this.stepTimes = [];
    // Number of Nanobots in Simulation
    this.numberOfNanobots = 1;
    // Heatmapscale
    this.heatmapscale = 1;
    // Counter for Update Function calls
    this.round = 0;
    //number of timesteps that are contained in data variable
    this.maxTimesteps = -1;
    // Last used timestamp ID in CSV File. If this changes, a new timestep begins
    this.lastTimestepId = "";
    // remember actual line that is processed while loading csv file
    this.dataloadcounter = 0;
    // particle id -> row index within the step that is being loaded (raw mode)
    this.stepIndex = {};
    // Step that is rendered in the gui
    this.actualDisplayedTimestep = -1;
    // If a file is larger than this, begin deleting steps
    this.maxalloweddatasets = 4000000;
    // Counter for deleted steps
    this.deletedTimesteps = 0;
    // How much data is loaded in each loading step
    this.timestepBufferSize = 1;
    // Flag to start or stop animation
    this.animationOn = true;
    // How fast should the animation run
    this.speedfactor = 140;
    // Contains all possible speed steps
    this.speedclass =[0,80,120,140,145,150,151,152,153,154,155,156,157,158,159];
    // Settings from the "# bvsvis" header line (null: no header)
    this.header = null;
    // true if column 4 holds seconds (MEHLISSA files, or header time=s)
    this.timeInSeconds = false;
    // Particle colouring in raw mode: "group" (vessel group of the model),
    // "zsign" (BVS: artery z > 0, vein z < 0) or "single"
    this.colorMode = "group";
    // Vessel model used for colouring (set by main.js)
    this.model = null;
    this.groupColors = [];
    // Highest vessel ID seen in the particle file (model consistency check)
    this.maxVesselId = 0;
    // Called when a header names a vessel model (set by main.js)
    this.onModelRequest = null;
    // clears all variables that contain information about the acutal file
    this.clear= function () {
        this.data = [];
        this.stepTimes = [];
        this.round = 0;
        this.maxTimesteps = -1;
        this.lastTimestepId = "";
        this.dataloadcounter = 0;
        this.stepIndex = {};
        this.actualDisplayedTimestep = -1;
        this.deletedTimesteps = 0;
        this.init = true;
        this.heatmap = false;
        this.header = null;
        this.timeInSeconds = false;
        this.maxVesselId = 0;
        this.timestepBufferSize = 1;
    };
    // Sets the vessel model and the colour of each vessel group
    this.setModel = function (model, groups) {
        this.model = model;
        this.groupColors = groups.map(function (g) {return new THREE.Color(g.color);});
        this.checkModel();
        this.redraw();
    };
    // Warns if the particle file refers to vessels the model does not have
    this.checkModel = function () {
        let elem = document.querySelector('#modelwarn');
        if (elem === null) {
            return;
        }
        if (this.model !== null && this.maxVesselId > this.model.count) {
            elem.innerHTML = "Particle file uses vessel IDs up to " + this.maxVesselId
                + ", but the model has only " + this.model.count + " vessels.";
        } else {
            elem.innerHTML = "";
        }
    };
    this.setColorMode = function (mode) {
        this.colorMode = mode;
        this.redraw();
    };
    // Renders the current step again (after a change of model or colours)
    this.redraw = function () {
        if (this.actualDisplayedTimestep >= 0 && this.actualDisplayedTimestep < this.data.length) {
            this.refresh(this.actualDisplayedTimestep);
            viewData.setDatarefresh();
        }
    };
    // Count how many rows are inside of data
    this.countDataSets = function() {
        let countdatasets = 0;
        for (let i = 0; i < this.data.length; i++) {
            countdatasets += this.data[i].length;
        }
        return countdatasets;
    };
    // checks if data has to much data, deletes rows if necessary
    this.reduceDataIfNecessary = function (){
        while (this.countDataSets() >  this.maxalloweddatasets){ // 4000000
            this.data.shift();
            this.stepTimes.shift();
            this.deletedTimesteps++;
            this.maxTimesteps--;
            this.actualDisplayedTimestep--;
        }
        if (this.actualDisplayedTimestep < 0){
            this.actualDisplayedTimestep = 0;
        }
    };
    // Reads "# bvsvis v2 key=value ..." into this.header
    this.parseHeader = function (line) {
        let header = {};
        line.replace(/^#\s*/, "").split(/\s+/).forEach(function (token) {
            let kv = token.split("=");
            if (kv.length === 2) {
                header[kv[0]] = kv[1];
            }
        });
        this.header = header;
        if (header.mode !== undefined) {
            this.heatmap = header.mode === "heatmap";
        }
        this.timeInSeconds = header.time === "s";
        if (header.model !== undefined && this.onModelRequest !== null) {
            this.onModelRequest(header.model);
        }
    };
    // gets a new Set of Data from the csv loader and processes it
    this.loadData = function(results) {
        // Clean data
        this.reduceDataIfNecessary();
        // Method is called by CSV Processor
        let beforeTimeSteps = this.maxTimesteps;
        for (let i = 0; i < results.length; i++) {
            let elem = results[i];
            if (typeof elem[0] === "string" && elem[0].trim().charAt(0) === "#") {
                if (this.init && this.maxTimesteps < 0 && /bvsvis/.test(elem.join(","))) {
                    this.parseHeader(elem.join(","));
                }
                continue; // comment line
            }
            if (elem.length < 5) {
                continue; // incomplete line
            }
            // file type from the first data row, unless a header gave it
            if (this.init && this.maxTimesteps < 0 && this.header === null) {
                this.heatmap = elem.length === 5;
                this.timeInSeconds = elem.length >= 12;
            }
            // Check if cycle has changed
            if (this.lastTimestepId !== elem[4]) {
                this.lastTimestepId = elem[4];
                this.maxTimesteps++;
                this.dataloadcounter = 0;
                this.stepIndex = {};
                this.data[this.maxTimesteps] = [];
                this.stepTimes[this.maxTimesteps] = elem[4];
            }
            // Insert new row of data
            if (this.heatmap){
                this.data[this.maxTimesteps][this.dataloadcounter] = {x: elem[1], y: elem[2], z: elem[3], count: elem[0]};
                this.dataloadcounter++;
            } else {
                let vessel = elem.length > 5 ? parseInt(elem[5]) : 0;
                if (vessel > this.maxVesselId) {
                    this.maxVesselId = vessel;
                }
                let row = {x: elem[1], y: elem[2], z: elem[3], vessel: vessel};
                // a particle listed twice in one step (MEHLISSA, t = 0):
                // keep the last position
                let known = this.stepIndex[elem[0]];
                if (known !== undefined) {
                    this.data[this.maxTimesteps][known] = row;
                } else {
                    this.stepIndex[elem[0]] = this.dataloadcounter;
                    this.data[this.maxTimesteps][this.dataloadcounter] = row;
                    this.dataloadcounter++;
                }
            }
        }
        this.updateGui();
        this.checkModel();
        // Update MaxStep
        let ctrlElem = document.querySelector('#maxstep');
        ctrlElem.innerHTML = this.deletedTimesteps + this.maxTimesteps + 1;
        // Update Buffersize
        if (this.timestepBufferSize < this.maxTimesteps - beforeTimeSteps){
            this.timestepBufferSize = this.maxTimesteps - beforeTimeSteps;
        }
        // If there is enough Data inside of the buffer, stop CSV loading process
        if (this.actualDisplayedTimestep + (this.timestepBufferSize * 2) < this.maxTimesteps && !csvLoader.isParsingDone) {
            csvLoader.holdParser();
        }
    };
    // Updates GUI
    this.updateGui = function(){
        // initial information setup
        if(this.init && this.data.length > 0) {
            this.init = false;
            if (!this.heatmap) {
                this.numberOfNanobots = this.data[0].length;
                this.heatmapscale = this.numberOfNanobots;
                document.getElementById("scale").style.display = "none";
                document.getElementById("colors").style.display = "block";
            } else {
                let nanobotCounter = 0;
                for (let i = 0; i < this.data[0].length; i++) {
                    nanobotCounter += parseInt(this.data[0][i].count);
                }
                this.numberOfNanobots = nanobotCounter;
                this.setHeatVal(100);
                document.getElementById("scale").style.display = "block";
                document.getElementById("colors").style.display = "none";
            }
            let ctrlElem = document.querySelector('#nanocount');
            ctrlElem.innerHTML = this.numberOfNanobots;
        }
    };
    // Colour of one particle in raw mode
    this.particleColor = function (row) {
        if (this.colorMode === "group" && this.model !== null) {
            let g = row.vessel >= 1 && row.vessel <= this.model.count ? this.model.groups[row.vessel - 1] : -1;
            return g >= 0 ? this.groupColors[g] : new THREE.Color(0x808080);
        }
        if (this.colorMode === "single") {
            return new THREE.Color(0xffff00);
        }
        return viewData.getThreeColor(row.z > 0 ? 1 : 0);
    };
    // refreshes gui
    this.refresh = function(cycle) {
        if (cycle >= 0 && cycle < this.data.length) {
            let localData = this.data[cycle];
            let positions = [];
            let colors = [];
            // setting Nanobot coordinates
            for (let i = 0; i < localData.length; i++) {
                positions.push(localData[i].x * scaling, localData[i].y * scaling, localData[i].z * scaling); // x, y, z
                let color = this.heatmap ? viewData.getThreeColor(localData[i].count / this.heatmapscale)
                    : this.particleColor(localData[i]);
                colors.push(color.r, color.g, color.b);
            }
            viewData.insertNewData(positions, colors);
            if (this.actualDisplayedTimestep + (this.timestepBufferSize * 2) > this.maxTimesteps && !csvLoader.isParsingDone) {
                csvLoader.resumeParser();
            }
            let ctrlElem = document.querySelector('#nanocount');
            if (this.heatmap){
                ctrlElem.innerHTML =  this.numberOfNanobots + " ("+ this.data[cycle].length + " points)";
            } else {
                ctrlElem.innerHTML = this.data[cycle].length;
            }
            let t = parseFloat(this.stepTimes[cycle]);
            let timeElem = document.querySelector('#simtime');
            if (timeElem !== null) {
                timeElem.innerHTML = this.timeInSeconds && !isNaN(t) ? "t = " + t + " s" : "";
            }
        }
    };
    // Go a step forward (or if true backwards)
    this.nextStep = function(backwards) {
        if (backwards && this.actualDisplayedTimestep > 0) {
            this.setCustomStep(this.actualDisplayedTimestep - 1)
        } else {
            this.setCustomStep(this.actualDisplayedTimestep + 1)
        }
    };
    // set a custom step from the gui (incl deleted steps)
    this.setStep = function (step){
        this.setCustomStep(step - this.deletedTimesteps + 1)
    };
    // Set a new step in the gui
    this.setCustomStep = function (step){
        let newstep = step;
        if (!csvLoader.isParsingDone && newstep > this.data.length){
            newstep = this.actualDisplayedTimestep;
        }
        else if (newstep < 0 || newstep > this.data.length){
            newstep = 0;
        }
        this.actualDisplayedTimestep = newstep;
        this.refresh(this.actualDisplayedTimestep);
        let elem = document.querySelector('#step');
        elem.innerHTML = (this.deletedTimesteps + this.actualDisplayedTimestep);
        viewData.setDatarefresh();
    };
    // Set Animation Speed Value or stop Animation
    this.setSpeedVal = function(val){
        if (val > 0 && val <= this.speedclass.length){
            this.animationOn = true;
            this.speedfactor = this.speedclass[val -1];
        } else if (val === "0"){
            this.animationOn = false;
        } else if (val < 0){
            val = 0;
        } else {
            val = this.speedclass.length;
        }
        return val;
    };
    // scales heatmap slider
    this.setHeatVal = function (val) {
        this.heatmapscale = Math.round(Math.sqrt(this.numberOfNanobots) * val / 100);
        let ctrlElem = document.querySelector('#heatmaptext');
        ctrlElem.innerHTML = Math.round(this.heatmapscale * 0.01) + " "
            + Math.round(this.heatmapscale  * 0.25) + " "
            + Math.round(this.heatmapscale  * 0.5) + " "
            + Math.round(this.heatmapscale  * 0.75) + " "
            + Math.round(this.heatmapscale);
    };
    /*  The animation would be to fast, if we step forward every time, the render animates something. Therefore we only
    animate some steps. This method checks if enough time has passed to render the next step in the simulation */
    this.isTimeForNextStep = function(){
        let res =  this.round % (160 - this.speedfactor) === 0;
        this.round++;
        return res;
    };
    // Animate gui and set next step
    this.updateData = function(datamodel){
        // !! External Method (Don't use this)
        if (viewData.isParticlesSet()) {
            // console.log("nothing to animate - Cycles:" + datamodel.maxTimesteps);
            if (datamodel.maxTimesteps > 1) {
                datamodel.refresh(1);
            }
        } else if (datamodel.animationOn === true) {
            if (datamodel.isTimeForNextStep() && datamodel.maxTimesteps >= 0) {
                datamodel.nextStep(false);
            }
        }
    }
}
// This class processes a CSV File
function CsvLoader(){
    // true if the parser is processing something at the moment
    this.parsingIsRunning = true;
    // true if the parser has finished all his work
    this.isParsingDone = true;
    // Contains parser object from papaparse
    this.parser;
    // Stops parsing for the moment
    this.holdParser = function () {
        this.unlockParser();
        this.parser.pause();
    };
    // removes visual indicator that Parser is running and unlocks resume method
    this.unlockParser = function () {
        this.parsingIsRunning = false;
        let ctrlElem = document.querySelector('#load');
        ctrlElem.innerHTML = "";
    };
    // loads a csv file
    this.loadcsv = function (args, callback, thisObject) {
        Papa.parse(args, {
            download: true,
            delimiter: ",",
            skipEmptyLines: true,
            chunk: function (results, parser) {
                thisObject.parser = parser;
                callback(results.data)
            },
            complete: function()
            {
                thisObject.isParsingDone = true;
                thisObject.unlockParser();
            }
        });
    };
    // check if the parser is busy or ready for work
    this.isParserFree = function () {
        return !this.parsingIsRunning || this.isParsingDone
    };
    // gets file and starts import process
    this.loadCsvFromFile = function (input, callback, csvLoader){
        if (this.isParserFree) {
            this.isParsingDone = false;
            this.loadcsv(input.files[input.files.length - 1], callback, csvLoader)
        }
    };
    // Loads the Vasculature File [Outdated]
    this.processVasculature = function (viewAnimation) {
        Papa.parse('gefaessystem.csv', {
            download: true,
            delimiter: ",",
            header: true,
            skipEmptyLines: true,
            complete: function (results, file) {
                for (let i = 0; i < results.data.length; i++) {
                    let key = results.data[i];
                    viewAnimation.addLine(key.x, key.y, key.z, key.x2, key.y2, key.z2);
                }
            }
        });
    };
    // Resume parsing
    this.resumeParser = function (){
        if (!this.parsingIsRunning && !this.isParsingDone) {
            this.parsingIsRunning = true;
            this.parser.resume();
            let ctrlElem = document.querySelector('#load');
            ctrlElem.innerHTML = "*";
        }
    }
}