import axiosAdmin from "./axiosAdmin"
import axiosPublic from "./axiosPublic"
import type {
  FixturePartido,
  FixturePartidoCreate,
  FixturePartidoUpdate,
  FixturePreviewResponse,
  TipoFixture,
  PlayoffPreviewResponse,
  PlayoffRonda,
  TipoFormatoPlayoff,
  TipoAsignacion,
  TipoRondaInicial,
  DueloManual,
  CruceUpdate,
  InformeCuadro,
} from "../types/fixture"

// ── Público ────────────────────────────────────────────────────────────────────

export async function listarProximosPartidos(torneoId?: number): Promise<FixturePartido[]> {
  const params = torneoId ? { torneo_id: torneoId } : {}
  const res = await axiosPublic.get<FixturePartido[]>("/fixture/proximos", { params })
  return res.data
}

export async function listarFixturePorTorneo(idTorneo: number): Promise<FixturePartido[]> {
  const res = await axiosPublic.get<FixturePartido[]>(`/fixture/torneo/${idTorneo}`)
  return res.data
}

export async function listarFixturePorTorneoAdmin(idTorneo: number): Promise<FixturePartido[]> {
  const res = await axiosAdmin.get<FixturePartido[]>(`/fixture/admin/torneo/${idTorneo}`)
  return res.data
}

export async function obtenerFixturePartido(id: number): Promise<FixturePartido> {
  const res = await axiosPublic.get<FixturePartido>(`/fixture/${id}`)
  return res.data
}

// ── Admin ──────────────────────────────────────────────────────────────────────

export async function programarPartido(data: FixturePartidoCreate): Promise<FixturePartido> {
  const res = await axiosAdmin.post<FixturePartido>("/fixture/", data)
  return res.data
}

export async function editarPartidoFixture(id: number, data: FixturePartidoUpdate): Promise<FixturePartido> {
  const res = await axiosAdmin.put<FixturePartido>(`/fixture/${id}`, data)
  return res.data
}

export async function eliminarPartidoFixture(id: number): Promise<void> {
  await axiosAdmin.delete(`/fixture/${id}`)
}

export async function previsualizarFixture(idTorneo: number, tipo: TipoFixture): Promise<FixturePreviewResponse> {
  const res = await axiosAdmin.post<FixturePreviewResponse>(`/fixture/preview/${idTorneo}`, { tipo })
  return res.data
}

export async function generarFixture(idTorneo: number, tipo: TipoFixture): Promise<FixturePartido[]> {
  const res = await axiosAdmin.post<FixturePartido[]>(`/fixture/generar/${idTorneo}`, { tipo })
  return res.data
}

export async function eliminarFixtureTorneo(idTorneo: number): Promise<void> {
  await axiosAdmin.delete(`/fixture/torneo/${idTorneo}`)
}

export async function previsualizarPlayoff(
  idTorneo: number,
  formato: TipoFormatoPlayoff,
  asignacion: TipoAsignacion,
  duelos?: DueloManual[],
  rondaInicial?: TipoRondaInicial | null,
  tercerPuesto: boolean = false,
): Promise<PlayoffPreviewResponse> {
  const res = await axiosAdmin.post<PlayoffPreviewResponse>(`/fixture/playoff/preview/${idTorneo}`, { formato, asignacion, duelos, ronda_inicial: rondaInicial ?? null, tercer_puesto: tercerPuesto })
  return res.data
}

export async function generarPlayoff(
  idTorneo: number,
  formato: TipoFormatoPlayoff,
  asignacion: TipoAsignacion,
  duelos?: DueloManual[],
  rondaInicial?: TipoRondaInicial | null,
  tercerPuesto: boolean = false,
): Promise<FixturePartido[]> {
  const res = await axiosAdmin.post<FixturePartido[]>(`/fixture/playoff/generar/${idTorneo}`, { formato, asignacion, duelos, ronda_inicial: rondaInicial ?? null, tercer_puesto: tercerPuesto })
  return res.data
}

export async function listarRondasPlayoff(idTorneo: number): Promise<PlayoffRonda[]> {
  const res = await axiosAdmin.get<PlayoffRonda[]>(`/fixture/playoff/rondas/${idTorneo}`)
  return res.data
}

export async function crearRondaPlayoff(idTorneo: number, nombre: string, idaYVuelta: boolean): Promise<PlayoffRonda> {
  const res = await axiosAdmin.post<PlayoffRonda>(`/fixture/playoff/rondas/${idTorneo}`, { nombre, ida_y_vuelta: idaYVuelta })
  return res.data
}

// ── Cuadro de playoff ─────────────────────────────────────────────────────────

/** Recalcula el cuadro con los resultados actuales y devuelve qué cambió. */
export async function recalcularCuadroPlayoff(idTorneo: number): Promise<InformeCuadro> {
  const res = await axiosAdmin.post<InformeCuadro>(`/fixture/playoff/recalcular/${idTorneo}`)
  return res.data
}

/** Cambia quién juega un cruce y recalcula el cuadro. */
export async function editarCrucePlayoff(idPartido: number, data: CruceUpdate): Promise<InformeCuadro> {
  const res = await axiosAdmin.put<InformeCuadro>(`/fixture/playoff/cruce/${idPartido}`, data)
  return res.data
}

/** Agrega el partido por el 3er puesto a un cuadro que no lo tiene. */
export async function agregarTercerPuestoPlayoff(idTorneo: number): Promise<InformeCuadro> {
  const res = await axiosAdmin.post<InformeCuadro>(`/fixture/playoff/tercer-puesto/${idTorneo}`)
  return res.data
}
