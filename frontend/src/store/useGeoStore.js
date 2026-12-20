import { create } from "zustand";

const DEFAULT_STATE = {
  region: { stateCode: "27", districtId: null, bbox: null },
  aoi: { selectedId: null, mode: "district", drawnGeoJson: null },
  filters: { dateFrom: null, dateTo: null, simplify: 0.005 },
  layers: {
    districts: { visible: true, opacity: 0.75 },
    basemap: "dark"
  },
  drawer: { open: false, tab: "inspector" },
  health: { status: "unknown", extensions: {} }
};

function readUrlParams() {
  if (typeof window === "undefined") return {};
  const params = new URLSearchParams(window.location.search);
  const stateCode = params.get("state") || "27";
  const aoiId = params.get("aoi");
  const layersParam = params.get("layers");
  const simplifyParam = Number(params.get("simplify"));

  return {
    region: { ...DEFAULT_STATE.region, stateCode, districtId: aoiId || null },
    aoi: { ...DEFAULT_STATE.aoi, selectedId: aoiId || null },
    filters: {
      ...DEFAULT_STATE.filters,
      simplify: Number.isFinite(simplifyParam) && simplifyParam >= 0 ? simplifyParam : 0.005
    },
    layers: {
      ...DEFAULT_STATE.layers,
      districts: {
        ...DEFAULT_STATE.layers.districts,
        visible: layersParam ? layersParam.split(",").includes("districts") : true
      }
    }
  };
}

function syncUrlParams(state) {
  if (typeof window === "undefined") return;
  const params = new URLSearchParams(window.location.search);
  params.set("state", state.region.stateCode);
  if (state.aoi.selectedId) {
    params.set("aoi", String(state.aoi.selectedId));
  } else {
    params.delete("aoi");
  }
  const active = [];
  if (state.layers.districts.visible) active.push("districts");
  params.set("layers", active.join(","));
  params.set("simplify", String(state.filters.simplify));

  const nextUrl = `${window.location.pathname}?${params.toString()}`;
  window.history.replaceState({}, "", nextUrl);
}

const initial = { ...DEFAULT_STATE, ...readUrlParams() };

export const useGeoStore = create((set, get) => ({
  ...initial,

  setHealth: (health) => set({ health }),

  selectDistrict: (districtId, bbox = null) => {
    set((state) => {
      const next = {
        ...state,
        region: { ...state.region, districtId, bbox: bbox ?? state.region.bbox },
        aoi: { ...state.aoi, selectedId: districtId, mode: "district" },
        drawer: { open: Boolean(districtId), tab: "inspector" }
      };
      syncUrlParams(next);
      return next;
    });
  },

  setDrawnAoi: (drawnGeoJson) => {
    set((state) => ({
      aoi: { ...state.aoi, mode: "custom", drawnGeoJson, selectedId: null },
      drawer: { open: Boolean(drawnGeoJson), tab: "inspector" }
    }));
  },

  setSimplify: (simplify) => {
    set((state) => {
      const next = { ...state, filters: { ...state.filters, simplify } };
      syncUrlParams(next);
      return next;
    });
  },

  toggleDistrictLayer: () => {
    set((state) => {
      const next = {
        ...state,
        layers: {
          ...state.layers,
          districts: {
            ...state.layers.districts,
            visible: !state.layers.districts.visible
          }
        }
      };
      syncUrlParams(next);
      return next;
    });
  },

  setDistrictOpacity: (opacity) => {
    set((state) => ({
      layers: {
        ...state.layers,
        districts: { ...state.layers.districts, opacity }
      }
    }));
  },

  setBasemap: (basemap) => {
    set((state) => ({
      layers: { ...state.layers, basemap }
    }));
  },

  openDrawer: (tab = "inspector") => set({ drawer: { open: true, tab } }),
  closeDrawer: () => set((state) => ({ drawer: { ...state.drawer, open: false } })),
  resetSelection: () => get().selectDistrict(null, null)
}));