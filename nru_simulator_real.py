#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════╗
║    SIMULADOR NRU — ASIGNACIÓN REAL DE MEMORIA RAM               ║
║    Not Recently Used · Para Ubuntu en VirtualBox (4 GB RAM)     ║
║    CON VISUALIZACIÓN TLB/RAM/HDD                                  ║
╚══════════════════════════════════════════════════════════════════╝

El PTBR apunta a la dirección de la entrada de la página actual en la tabla.
Cada página muestra si está en:
  • TLB: caché de traducción rápida
  • RAM: memoria física (marco asignado)
  • HDD: en disco (fallo de página)

Ejecutar: python3 nru_simulator_real.py
"""

import tkinter as tk
from tkinter import ttk
import random, gc, threading, os
from dataclasses import dataclass
from typing import Optional, Dict, List, Tuple
import time

# ════════════════════════════════════════════════════════
#  CONFIGURACIÓN
# ════════════════════════════════════════════════════════
PAGE_SIZE_MB  = 256
NUM_FRAMES    = 8
NUM_PAGES     = 12
TLB_SIZE      = 4
CLOCK_PERIOD  = 5000
POLL_MS       = 900
MAX_ALLOC_PCT = 84
CONTEXT_HIGHLIGHT_TIME = 1500

# Dirección base de la tabla de páginas (una sola tabla global)
PTBR_BASE_ADDRESS = 0x01000000

# Rangos de procesos (para simular cambios de contexto)
PROCESS_RANGES = {
    "A": (0, 3, "#3498db"),
    "B": (4, 7, "#e67e22"),
    "C": (8, 11, "#9b59b6"),
}

# Colores NRU
NRU_COLORS = {0: "#27ae60", 1: "#e67e22", 2: "#2980b9", 3: "#c0392b"}
NRU_LABELS = {
    0: "C0: R=0,M=0  no ref, limpio",
    1: "C1: R=0,M=1  no ref, sucio",
    2: "C2: R=1,M=0  referenciado, limpio",
    3: "C3: R=1,M=1  ref + sucio",
}

PROCESS_COLORS = {"A": "#3498db", "B": "#e67e22", "C": "#9b59b6"}
CONTEXT_SWITCH_COLOR = "#f1c40f"

# Colores para estados
TLB_COLOR = "#9b59b6"  # Púrpura para TLB
RAM_COLOR = "#2ecc71"  # Verde para RAM
HDD_COLOR = "#e74c3c"  # Rojo para HDD

# ════════════════════════════════════════════════════════
#  UTILIDADES
# ════════════════════════════════════════════════════════
_IS_LINUX = os.path.exists("/proc/meminfo")

def get_ram_info() -> dict:
    try:
        if _IS_LINUX:
            raw = {}
            with open("/proc/meminfo") as f:
                for line in f:
                    parts = line.split()
                    if len(parts) >= 2:
                        raw[parts[0].rstrip(":")] = int(parts[1])
            total = raw.get("MemTotal", 4 * 1024 * 1024) // 1024
            avail = raw.get("MemAvailable", 3 * 1024 * 1024) // 1024
        else:
            import ctypes
            class _MS(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]
            m = _MS()
            m.dwLength = ctypes.sizeof(m)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m))
            total = m.ullTotalPhys // (1024 ** 2)
            avail = m.ullAvailPhys // (1024 ** 2)
        used = total - avail
        return {"total_mb": total, "used_mb": used, "avail_mb": avail, "pct": used / max(total, 1) * 100}
    except:
        return {"total_mb": 4096, "used_mb": 1500, "avail_mb": 2596, "pct": 36.6}

def alloc_real(size_mb: int) -> Optional[bytearray]:
    try:
        size = size_mb * 1024 * 1024
        data = bytearray(size)
        for offset in range(0, size, 4096):
            data[offset] = 0xAB
        return data
    except MemoryError:
        return None

def free_real(data: Optional[bytearray]):
    if data is None: return
    del data
    gc.collect()
    if _IS_LINUX:
        try:
            import ctypes
            ctypes.CDLL("libc.so.6").malloc_trim(0)
        except: pass

def get_process_from_page(page_id: int) -> tuple:
    for proc, (start, end, color) in PROCESS_RANGES.items():
        if start <= page_id <= end:
            return proc, color
    return "?", "#ffffff"

def get_pte_address(page_id: int) -> str:
    """Devuelve la dirección de la entrada de página (PTE) en la tabla"""
    offset = page_id * 32  # Cada entrada ocupa 32 bytes
    return f"0x{PTBR_BASE_ADDRESS + offset:08X}"

# ════════════════════════════════════════════════════════
#  ESTRUCTURAS DE DATOS
# ════════════════════════════════════════════════════════
@dataclass
class PageEntry:
    page_id: int
    frame_number: Optional[int] = None
    presence_bit: int = 0   # P: Presente en RAM
    access_bit: int = 0     # A: Accedida
    dirty_bit: int = 0      # M: Modificada (sucio)
    reference_bit: int = 0  # R: Referenciada
    cache_bit: int = 1      # C: Cacheable

    @property
    def nru_class(self) -> int:
        return self.reference_bit * 2 + self.dirty_bit

    @property
    def virtual_address(self) -> str:
        return f"0x{self.page_id * PAGE_SIZE_MB * 1024 * 1024:08X}"

    @property
    def physical_address(self) -> Optional[str]:
        if self.frame_number is not None:
            return f"0x{self.frame_number * PAGE_SIZE_MB * 1024 * 1024:08X}"
        return None
    
    @property
    def page_table_entry_address(self) -> str:
        """Dirección de esta entrada en la tabla de páginas"""
        return get_pte_address(self.page_id)
    
    @property
    def process(self) -> str:
        proc, _ = get_process_from_page(self.page_id)
        return proc
    
    @property
    def bits_display(self) -> str:
        """Muestra los bits en formato legible"""
        return f"P:{self.presence_bit} A:{self.access_bit} M:{self.dirty_bit} R:{self.reference_bit}"
    
    def get_location(self, in_tlb: bool) -> str:
        """Devuelve la ubicación actual de la página: TLB, RAM o HDD"""
        if in_tlb:
            return "TLB"
        elif self.presence_bit == 1:
            return "RAM"
        else:
            return "HDD"
    
    def get_location_color(self, in_tlb: bool) -> str:
        """Devuelve el color según la ubicación"""
        if in_tlb:
            return TLB_COLOR
        elif self.presence_bit == 1:
            return RAM_COLOR
        else:
            return HDD_COLOR

@dataclass
class FrameSlot:
    frame_id: int
    page_id: Optional[int] = None
    @property
    def is_free(self) -> bool: return self.page_id is None

@dataclass
class TLBEntry:
    page_id: int
    frame_id: int
    valid: bool = True

# ════════════════════════════════════════════════════════
#  MOTOR NRU
# ════════════════════════════════════════════════════════
class NRUEngine:
    def __init__(self):
        self.frames = [FrameSlot(i) for i in range(NUM_FRAMES)]
        self.page_table = {i: PageEntry(i) for i in range(NUM_PAGES)}
        self.tlb = []
        self._allocs = {}
        self._lock = threading.Lock()
        
        self.page_hits = 0
        self.page_faults = 0
        self.tlb_hits = 0
        self.tlb_misses = 0
        self.replacements = 0
        self.disk_writes = 0
        self.total = 0
        self.context_switches = 0
        
        self.current_process = "A"
        self.last_page_id = None
        self.last_evicted = None
        self.context_switch_time = 0
        self.context_switch_active = False
        
        # PTBR actual - apunta a la PTE de la página actual
        self.current_pte_address = get_pte_address(0)  # Inicia con página 0
        
        self.mmu_op = "---"
        self.mmu_virt = "---"
        self.mmu_phys = "---"
        self.mmu_tlb = "---"
        self.mmu_result = "---"
        self.mmu_proc = "A"
        
        self.event_log = []

    def _tlb_get(self, pid: int) -> Optional[int]:
        for e in self.tlb:
            if e.valid and e.page_id == pid:
                return e.frame_id
        return None

    def _tlb_put(self, pid: int, fid: int):
        for e in self.tlb:
            if e.page_id == pid:
                e.frame_id = fid
                e.valid = True
                return
        if len(self.tlb) >= TLB_SIZE:
            self.tlb.pop(0)
        self.tlb.append(TLBEntry(pid, fid))

    def _tlb_inv(self, pid: int):
        for e in self.tlb:
            if e.page_id == pid:
                e.valid = False

    def _free_frame(self) -> Optional[FrameSlot]:
        for f in self.frames:
            if f.is_free:
                return f
        return None

    def _victim_nru(self):
        by_cls = {0: [], 1: [], 2: [], 3: []}
        for f in self.frames:
            if f.page_id is not None:
                p = self.page_table[f.page_id]
                by_cls[p.nru_class].append((f, p))
        for cls in range(4):
            if by_cls[cls]:
                return random.choice(by_cls[cls])
        return None, None

    def _alloc_page(self, pid: int) -> str:
        ri = get_ram_info()
        if ri["pct"] >= MAX_ALLOC_PCT:
            return f" ⚠ RAM al {ri['pct']:.0f}%"
        data = alloc_real(PAGE_SIZE_MB)
        if data is None:
            return " ⚠ MemoryError"
        with self._lock:
            self._allocs[pid] = data
        return f" +{PAGE_SIZE_MB}MB"

    def _free_page(self, pid: int):
        with self._lock:
            data = self._allocs.pop(pid, None)
        if data:
            free_real(data)

    def _load(self, page: PageEntry, frame: FrameSlot, write: bool):
        frame.page_id = page.page_id
        page.frame_number = frame.frame_id
        page.presence_bit = 1
        page.reference_bit = 1
        page.access_bit = 1
        page.dirty_bit = 1 if write else 0

    def _evict(self, page: PageEntry, frame: FrameSlot):
        if page.dirty_bit:
            self.disk_writes += 1
        self._free_page(page.page_id)
        page.presence_bit = 0
        page.frame_number = None
        page.reference_bit = 0
        page.dirty_bit = 0
        page.access_bit = 0
        frame.page_id = None
        self._tlb_inv(page.page_id)

    def access(self, page_id: int, write: bool = False) -> str:
        self.total += 1
        self.last_page_id = page_id
        self.last_evicted = None
        page = self.page_table[page_id]
        
        # Actualizar PTBR para que apunte a la PTE de esta página
        old_pte = self.current_pte_address
        self.current_pte_address = get_pte_address(page_id)
        
        new_process, _ = get_process_from_page(page_id)
        
        # Detectar cambio de contexto (cambio de rango de proceso)
        if self.current_process != new_process:
            self.context_switches += 1
            self.context_switch_time = time.time()
            self.context_switch_active = True
            old_proc = self.current_process
            self.current_process = new_process
            self.event_log.append(("context",
                f"↺ CAMBIO DE CONTEXTO: Proceso {old_proc} → {new_process} (página {page_id})\n"
                f"   PTBR ahora apunta a PTE: {self.current_pte_address}"))

        self.mmu_op = "WRITE" if write else "READ"
        self.mmu_virt = page.virtual_address
        self.mmu_proc = new_process

        fid = self._tlb_get(page_id)
        if fid is not None and page.presence_bit == 1:
            self.tlb_hits += 1
            self.mmu_tlb = "TLB HIT ✓"
        else:
            self.tlb_misses += 1
            self.mmu_tlb = "TLB MISS ✗"

        if page.presence_bit == 1:
            self.page_hits += 1
            page.reference_bit = 1
            page.access_bit = 1
            if write:
                page.dirty_bit = 1
            self._tlb_put(page_id, page.frame_number)
            self.mmu_phys = page.physical_address
            self.mmu_result = "HIT"
            
            # Determinar ubicación para el log
            location = "TLB" if fid is not None else "RAM"
            note = f" [WRITE]" if write else ""
            self.event_log.append(("hit",
                f"✓ HIT    P{page_id:02d} → M{page.frame_number} [{new_process}] "
                f"Ubicación: {location} PTE={self.current_pte_address}{note}"))
            return "hit"
        else:
            self.page_faults += 1
            ff = self._free_frame()
            if ff:
                note = self._alloc_page(page_id)
                self._load(page, ff, write)
                self.mmu_phys = page.physical_address
                self.mmu_result = "FALLO"
                self.event_log.append(("fault",
                    f"✗ FALLO  P{page_id:02d} → M{ff.frame_id} (libre) [{new_process}] "
                    f"Ubicación: HDD → RAM PTE={self.current_pte_address}{note}"))
            else:
                vf, vp = self._victim_nru()
                if vf and vp:
                    old_id = vp.page_id
                    old_cls = vp.nru_class
                    old_proc, _ = get_process_from_page(old_id)
                    disk_n = " [SUCIO→DISCO]" if vp.dirty_bit else ""
                    self._evict(vp, vf)
                    note = self._alloc_page(page_id)
                    self._load(page, vf, write)
                    self.last_evicted = old_id
                    self.replacements += 1
                    self.mmu_phys = page.physical_address
                    self.mmu_result = "FALLO"
                    self.event_log.append(("replace",
                        f"✗ FALLO  P{page_id:02d} → M{vf.frame_id} reemplaza P{old_id:02d} "
                        f"[{old_proc} C{old_cls}] Ubicación: HDD → RAM{disk_n} "
                        f"PTE={self.current_pte_address}{note}"))
            self._tlb_inv(page_id)
            self._tlb_put(page_id, page.frame_number)
            return "fault"

    def clock_reset(self):
        n = sum(1 for p in self.page_table.values() if p.presence_bit == 1 and p.reference_bit == 1)
        for p in self.page_table.values():
            if p.presence_bit == 1:
                p.reference_bit = 0
        if n:
            self.event_log.append(("clock", f"⟳ CLOCK INTERRUPT — {n} bits R → 0"))

    def sim_stats(self) -> dict:
        used = sum(1 for f in self.frames if not f.is_free)
        return {
            "used": used, "total": NUM_FRAMES,
            "used_mb": used * PAGE_SIZE_MB,
            "total_mb": NUM_FRAMES * PAGE_SIZE_MB,
            "pct": used / NUM_FRAMES * 100,
            "hit_rate": self.page_hits / max(self.total, 1) * 100,
            "tlb_rate": self.tlb_hits / max(self.total, 1) * 100,
            "context_switches": self.context_switches,
        }
    
    def get_process_pages(self) -> dict:
        stats = {}
        for proc, (start, end, color) in PROCESS_RANGES.items():
            pages_in_ram = sum(1 for pid in range(start, end+1) if self.page_table[pid].presence_bit == 1)
            stats[proc] = {
                "pages_in_ram": pages_in_ram,
                "total_pages": end - start + 1,
                "color": color,
                "active": (proc == self.current_process)
            }
        return stats
    
    def is_page_in_tlb(self, page_id: int) -> bool:
        """Verifica si una página está en TLB"""
        for e in self.tlb:
            if e.valid and e.page_id == page_id:
                return True
        return False

    def cleanup(self):
        for pid in list(self._allocs.keys()):
            self._free_page(pid)

# ════════════════════════════════════════════════════════
#  INTERFAZ GRÁFICA
# ════════════════════════════════════════════════════════
BG = "#0f0f1a"
PANEL = "#16213e"
HEADER = "#0f3460"
ACCENT = "#00d4ff"
FG = "#ecf0f1"
DIM = "#7f8c8d"
GREEN = "#2ecc71"
RED = "#e74c3c"
ORANGE = "#e67e22"
BLUE = "#3498db"
PURPLE = "#9b59b6"
YELLOW = "#f1c40f"

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("Simulador NRU — Visualización TLB/RAM/HDD")
        self.configure(bg=BG)
        self.geometry("1500x950")
        self.resizable(True, True)

        self.engine = NRUEngine()
        self.auto_on = False
        self._busy = False
        self._log_n = 0
        self._ram_info = get_ram_info()

        self._setup_styles()
        self._build_ui()
        self._poll_ram()
        self._clock_tick()
        self._refresh()
        self._check_context_timeout()

        self.protocol("WM_DELETE_WINDOW", self._close)
        self.update_idletasks()
        x = (self.winfo_screenwidth() - self.winfo_width()) // 2
        y = (self.winfo_screenheight() - self.winfo_height()) // 2
        self.geometry(f"+{x}+{y}")

    def _setup_styles(self):
        s = ttk.Style()
        s.theme_use("clam")
        s.configure("Treeview", background=PANEL, foreground=FG,
                    fieldbackground=PANEL, rowheight=19, font=("Consolas", 8))
        s.configure("Treeview.Heading", background=HEADER, foreground=ACCENT,
                    font=("Consolas", 8, "bold"))
        s.map("Treeview", background=[("selected", "#1a3a5c")])

    def _build_ui(self):
        # Título
        hdr = tk.Frame(self, bg=HEADER, pady=5)
        hdr.pack(fill=tk.X)
        tk.Label(hdr, text="SIMULADOR NRU — VISUALIZACIÓN TLB/RAM/HDD",
                 font=("Consolas", 13, "bold"), fg=ACCENT, bg=HEADER).pack()
        tk.Label(hdr,
                 text=f"{NUM_FRAMES} marcos × {PAGE_SIZE_MB} MB = {NUM_FRAMES*PAGE_SIZE_MB} MB asignables  |  "
                       f"Páginas 0-3: A  4-7: B  8-11: C  |  TLB:{TLB_SIZE} entradas",
                 font=("Consolas", 7), fg=DIM, bg=HEADER).pack()

        # Leyenda de estados
        legend_frame = tk.Frame(hdr, bg=HEADER)
        legend_frame.pack(pady=2)
        tk.Label(legend_frame, text="📌 TLB: ", font=("Consolas", 7), fg=PURPLE, bg=HEADER).pack(side=tk.LEFT)
        tk.Label(legend_frame, text="💾 RAM: ", font=("Consolas", 7), fg=GREEN, bg=HEADER).pack(side=tk.LEFT, padx=5)
        tk.Label(legend_frame, text="💿 HDD: ", font=("Consolas", 7), fg=RED, bg=HEADER).pack(side=tk.LEFT)

        # RAM real
        self._build_ram_section(self)

        # Cuerpo principal
        body = tk.Frame(self, bg=BG)
        body.pack(fill=tk.BOTH, expand=True, padx=5, pady=3)

        left = tk.Frame(body, bg=BG)
        right = tk.Frame(body, bg=BG, width=480)
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        right.pack(side=tk.RIGHT, fill=tk.BOTH, padx=(4, 0))
        right.pack_propagate(False)

        self._build_frames_section(left)
        self._build_page_table(left)
        self._build_mmu(right)
        self._build_stats(right)
        self._build_controls(right)
        self._build_log(right)

    def _build_ram_section(self, parent):
        body = tk.Frame(parent, bg="#12103a")
        body.pack(fill=tk.X)
        row = tk.Frame(body, bg="#12103a")
        row.pack(fill=tk.X, padx=8, pady=3)
        tk.Label(row, text="RAM Real:", font=("Consolas", 8), fg=DIM, bg="#12103a").pack(side=tk.LEFT)
        self.lbl_ram_pct = tk.Label(row, text="--.-%", font=("Consolas", 9, "bold"), fg=GREEN, bg="#12103a")
        self.lbl_ram_pct.pack(side=tk.LEFT, padx=5)
        self.lbl_ram_size = tk.Label(row, text="--- MB / --- MB", font=("Consolas", 8), fg=DIM, bg="#12103a")
        self.lbl_ram_size.pack(side=tk.LEFT)
        self.real_bar = tk.Canvas(body, height=30, bg=BG, highlightthickness=0)
        self.real_bar.pack(fill=tk.X, padx=8, pady=(0, 5))

    def _build_frames_section(self, parent):
        self._sec_hdr(parent, f"MARCOS FÍSICOS ({NUM_FRAMES} × {PAGE_SIZE_MB} MB)")
        top = tk.Frame(parent, bg=PANEL)
        top.pack(fill=tk.X, padx=6, pady=3)
        tk.Label(top, text="Uso:", font=("Consolas", 8), fg=DIM, bg=PANEL).pack(side=tk.LEFT)
        self.lbl_sim_pct = tk.Label(top, text="0.0%", font=("Consolas", 9, "bold"), fg=GREEN, bg=PANEL)
        self.lbl_sim_pct.pack(side=tk.LEFT, padx=5)
        self.lbl_sim_size = tk.Label(top, text="0 MB / -- MB", font=("Consolas", 8), fg=DIM, bg=PANEL)
        self.lbl_sim_size.pack(side=tk.LEFT)

        frames_row = tk.Frame(parent, bg=PANEL)
        frames_row.pack(fill=tk.X, padx=6, pady=(0, 5))
        self._fw = []
        for i in range(NUM_FRAMES):
            # Marco más grande para mostrar más información
            c = tk.Frame(frames_row, bg=BG, relief=tk.GROOVE, bd=1, width=130, height=100)
            c.pack(side=tk.LEFT, padx=2)
            c.pack_propagate(False)
            
            # Número de marco
            tk.Label(c, text=f"M{i}", font=("Consolas", 7, "bold"), fg=ACCENT, bg=BG).pack(pady=(2,0))
            
            # Proceso
            proc_l = tk.Label(c, text="---", font=("Consolas", 7), fg=DIM, bg=BG)
            proc_l.pack()
            
            # Página
            pid_l = tk.Label(c, text="LIBRE", font=("Consolas", 8, "bold"), fg="#2c3e50", bg=BG)
            pid_l.pack()
            
            # Bits R y M
            bits_l = tk.Label(c, text="", font=("Consolas", 7), fg=YELLOW, bg=BG)
            bits_l.pack()
            
            # Estado (TLB/RAM/HDD) - solo RAM para marcos ocupados
            state_l = tk.Label(c, text="", font=("Consolas", 7, "bold"), bg=BG)
            state_l.pack()
            
            # Tamaño
            size_l = tk.Label(c, text="0 MB", font=("Consolas", 7), fg=DIM, bg=BG)
            size_l.pack()
            
            self._fw.append((c, proc_l, pid_l, bits_l, state_l, size_l))

    def _build_page_table(self, parent):
        self._sec_hdr(parent, "TABLA DE PÁGINAS - Estado: TLB/RAM/HDD")
        
        # Frame para la tabla
        table_frame = tk.Frame(parent, bg=PANEL)
        table_frame.pack(fill=tk.BOTH, expand=True, padx=6, pady=5)
        
        # Treeview con columna de estado
        cols = ("pag", "proc", "marco", "P", "A", "M", "R", "estado", "clase", "pte")
        self.tree = ttk.Treeview(table_frame, columns=cols, show="headings", height=8)
        
        # Configurar cabeceras
        self.tree.heading("pag", text="Página")
        self.tree.heading("proc", text="Proc")
        self.tree.heading("marco", text="Marco")
        self.tree.heading("P", text="Presente")
        self.tree.heading("A", text="Accedido")
        self.tree.heading("M", text="Modificado")
        self.tree.heading("R", text="Referencia")
        self.tree.heading("estado", text="Estado")
        self.tree.heading("clase", text="Clase NRU")
        self.tree.heading("pte", text="PTE Addr")
        
        # Configurar anchos
        self.tree.column("pag", width=50, anchor=tk.CENTER)
        self.tree.column("proc", width=45, anchor=tk.CENTER)
        self.tree.column("marco", width=55, anchor=tk.CENTER)
        self.tree.column("P", width=60, anchor=tk.CENTER)
        self.tree.column("A", width=60, anchor=tk.CENTER)
        self.tree.column("M", width=70, anchor=tk.CENTER)
        self.tree.column("R", width=70, anchor=tk.CENTER)
        self.tree.column("estado", width=70, anchor=tk.CENTER)
        self.tree.column("clase", width=80, anchor=tk.CENTER)
        self.tree.column("pte", width=100, anchor=tk.CENTER)
        
        # Scrollbar
        vsb = ttk.Scrollbar(table_frame, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)
        
        # Configurar tags para colores
        for tag, bg in [("hit","#1a4a6e"), ("replace","#4a1a1a"), ("c0","#0d2b1a"),
                        ("c1","#2b1f0d"), ("c2","#0d1f2b"), ("c3","#2b0d0d"),
                        ("context", CONTEXT_SWITCH_COLOR)]:
            self.tree.tag_configure(tag, background=bg)
        
        # Tags para estados
        self.tree.tag_configure("tlb", foreground=PURPLE, font=("Consolas", 8, "bold"))
        self.tree.tag_configure("ram", foreground=GREEN, font=("Consolas", 8, "bold"))
        self.tree.tag_configure("hdd", foreground=RED, font=("Consolas", 8, "bold"))

    def _build_mmu(self, parent):
        self._sec_hdr(parent, "MMU")
        body = tk.Frame(parent, bg=PANEL)
        body.pack(fill=tk.X, pady=5)

        # PTBR - apunta a la PTE actual
        ptbr_frame = tk.Frame(body, bg=BG, relief=tk.GROOVE, bd=2)
        ptbr_frame.pack(fill=tk.X, padx=8, pady=5)
        
        tk.Label(ptbr_frame, text="PTBR (Page Table Base Register) - apunta a PTE actual", 
                font=("Consolas", 9, "bold"), fg=ACCENT, bg=BG).pack(pady=(2,0))
        
        # Dirección de la PTE actual
        self.ptbr_value = tk.Label(ptbr_frame, text=get_pte_address(0),
                                   font=("Consolas", 12, "bold"), fg=YELLOW, bg=BG)
        self.ptbr_value.pack(pady=2)
        
        # Información de la página actual
        self.current_page_info = tk.Label(ptbr_frame, 
                                         text="Página actual: 0 | Proceso A",
                                         font=("Consolas", 8), fg=DIM, bg=BG)
        self.current_page_info.pack()
        
        self.proc_active = tk.Label(ptbr_frame, text="Proceso A activo",
                                    font=("Consolas", 8, "bold"), 
                                    fg=PROCESS_COLORS["A"], bg=BG)
        self.proc_active.pack(pady=(0,2))

        # MMU info
        self._mmu = {}
        for key, lbl, col, w in [
            ("op", "Op", ORANGE, 40), ("proc", "Proc", BLUE, 40),
            ("virt", "Virtual", BLUE, 100), ("phys", "Física", GREEN, 100),
            ("tlb", "TLB", PURPLE, 90), ("res", "Result", RED, 60)
        ]:
            row = tk.Frame(body, bg=PANEL)
            row.pack(fill=tk.X, padx=8, pady=1)
            tk.Label(row, text=f"{lbl}:", font=("Consolas", 8), fg=DIM,
                    bg=PANEL, width=8, anchor=tk.W).pack(side=tk.LEFT)
            v = tk.Label(row, text="---", font=("Consolas", 8, "bold"),
                        fg=col, bg=PANEL, width=w, anchor=tk.W)
            v.pack(side=tk.LEFT)
            self._mmu[key] = v

        # TLB
        tk.Label(body, text="TLB (caché de traducciones):", font=("Consolas", 8, "bold"),
                fg=ACCENT, bg=PANEL).pack(anchor=tk.W, padx=8, pady=(5,0))
        self._tlb_lbls = []
        for i in range(TLB_SIZE):
            l = tk.Label(body, text=f"  [{i}] vacío", font=("Consolas", 7),
                        fg=DIM, bg=PANEL, anchor=tk.W)
            l.pack(fill=tk.X, padx=8)
            self._tlb_lbls.append(l)

    def _build_stats(self, parent):
        self._sec_hdr(parent, "ESTADÍSTICAS")
        body = tk.Frame(parent, bg=PANEL)
        body.pack(fill=tk.X, pady=5)

        self._stat = {}
        for key, txt, col in [
            ("hits", "Page Hits", GREEN), ("faults", "Page Faults", RED),
            ("hrate", "Hit Rate", BLUE), ("tlbh", "TLB Hits", PURPLE),
            ("rep", "Reemplazos", ORANGE), ("disk", "Disk Writes", "#e74c3c"),
            ("context", "Ctx Sw", YELLOW), ("total", "Total", FG)
        ]:
            row = tk.Frame(body, bg=PANEL)
            row.pack(fill=tk.X, padx=8, pady=1)
            tk.Label(row, text=f"{txt}:", font=("Consolas", 8), fg=DIM,
                    bg=PANEL, width=12, anchor=tk.W).pack(side=tk.LEFT)
            v = tk.Label(row, text="0", font=("Consolas", 8, "bold"),
                        fg=col, bg=PANEL)
            v.pack(side=tk.LEFT)
            self._stat[key] = v

        # Páginas por proceso
        tk.Label(body, text="Páginas en RAM por proceso:", font=("Consolas", 8, "bold"),
                fg=ACCENT, bg=PANEL).pack(anchor=tk.W, padx=8, pady=(5,1))
        self._proc_stats = []
        for proc, (start, end, color) in PROCESS_RANGES.items():
            row = tk.Frame(body, bg=PANEL)
            row.pack(fill=tk.X, padx=8, pady=1)
            tk.Frame(row, bg=color, width=10, height=10).pack(side=tk.LEFT, padx=(0,5))
            tk.Label(row, text=f"Proc {proc}:", font=("Consolas", 8),
                    fg=color, bg=PANEL, width=8, anchor=tk.W).pack(side=tk.LEFT)
            pages = tk.Label(row, text="0/4", font=("Consolas", 8, "bold"),
                            fg=DIM, bg=PANEL)
            pages.pack(side=tk.LEFT)
            self._proc_stats.append((proc, pages))

    def _build_controls(self, parent):
        self._sec_hdr(parent, "CONTROL")
        body = tk.Frame(parent, bg=PANEL)
        body.pack(fill=tk.X, pady=5)

        r1 = tk.Frame(body, bg=PANEL)
        r1.pack(fill=tk.X, padx=8, pady=2)
        tk.Label(r1, text="Página (0-11):", font=("Consolas", 8), fg=DIM, bg=PANEL).pack(side=tk.LEFT)
        self.page_var = tk.StringVar(value="0")
        tk.Spinbox(r1, from_=0, to=NUM_PAGES-1, textvariable=self.page_var,
                   width=4, font=("Consolas", 8), bg=BG, fg=FG).pack(side=tk.LEFT, padx=4)
        self.write_var = tk.BooleanVar(value=False)
        tk.Checkbutton(r1, text="Write (modifica)", variable=self.write_var,
                       font=("Consolas", 8), fg=ORANGE, bg=PANEL,
                       selectcolor=BG).pack(side=tk.LEFT)

        def btn(t, cmd, bg):
            return tk.Button(body, text=t, command=cmd, bg=bg, fg="white",
                           font=("Consolas", 8, "bold"), relief=tk.FLAT, padx=8, pady=2)

        r2 = tk.Frame(body, bg=PANEL)
        r2.pack(fill=tk.X, padx=8, pady=2)
        btn("Acceder", self._access, "#27ae60").pack(side=tk.LEFT, padx=2)
        btn("Random", self._access_rand, "#2980b9").pack(side=tk.LEFT, padx=2)
        self._btn_auto = btn("▶ Auto", self._toggle_auto, "#8e44ad")
        self._btn_auto.pack(side=tk.LEFT, padx=2)

        r3 = tk.Frame(body, bg=PANEL)
        r3.pack(fill=tk.X, padx=8, pady=2)
        btn("Reset R", self._do_reset, "#d35400").pack(side=tk.LEFT, padx=2)
        btn("Reiniciar", self._reinit, "#c0392b").pack(side=tk.LEFT, padx=2)

        r4 = tk.Frame(body, bg=PANEL)
        r4.pack(fill=tk.X, padx=8, pady=2)
        tk.Label(r4, text="Vel:", font=("Consolas", 8), fg=DIM, bg=PANEL).pack(side=tk.LEFT)
        self.speed_var = tk.IntVar(value=2000)
        tk.Scale(r4, from_=500, to=5000, orient=tk.HORIZONTAL,
                variable=self.speed_var, bg=PANEL, fg=DIM,
                troughcolor=BG, length=100, showvalue=False).pack(side=tk.LEFT, padx=3)
        self.lbl_spd = tk.Label(r4, text="2000ms", font=("Consolas", 7), fg=DIM, bg=PANEL)
        self.lbl_spd.pack(side=tk.LEFT)
        self.speed_var.trace_add("write", lambda *_: self.lbl_spd.config(text=f"{self.speed_var.get()}ms"))

        self.lbl_busy = tk.Label(body, text="", font=("Consolas", 8), fg=ORANGE, bg=PANEL)
        self.lbl_busy.pack(pady=2)

    def _build_log(self, parent):
        self._sec_hdr(parent, "LOG DE EVENTOS")
        body = tk.Frame(parent, bg=PANEL)
        body.pack(fill=tk.BOTH, expand=True, pady=5)

        lf = tk.Frame(body, bg=PANEL)
        lf.pack(fill=tk.BOTH, expand=True, padx=6, pady=4)

        self.log_txt = tk.Text(lf, height=8, bg=BG, fg=FG,
                               font=("Consolas", 7), wrap=tk.WORD,
                               state=tk.DISABLED)
        vsb = ttk.Scrollbar(lf, orient=tk.VERTICAL, command=self.log_txt.yview)
        self.log_txt.configure(yscrollcommand=vsb.set)
        self.log_txt.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        vsb.pack(side=tk.RIGHT, fill=tk.Y)

        for tag, col in [("hit",GREEN), ("fault",RED), ("replace",ORANGE),
                        ("clock",PURPLE), ("context",YELLOW), ("warn","#f39c12")]:
            self.log_txt.tag_config(tag, foreground=col)

    def _sec_hdr(self, parent, title):
        h = tk.Frame(parent, bg=HEADER, pady=2)
        h.pack(fill=tk.X, pady=(4,0))
        tk.Label(h, text=f"  {title}", font=("Consolas", 9, "bold"),
                fg=ACCENT, bg=HEADER).pack(anchor=tk.W)

    # ─── Actualizaciones ─────────────────────────────────
    def _refresh(self):
        self._upd_ram()
        self._upd_frames()
        self._upd_table()
        self._upd_mmu()
        self._upd_stats()
        self._upd_log()

    def _upd_ram(self):
        ri = self._ram_info
        pct = ri["pct"]
        col = GREEN if pct < 60 else ORANGE if pct < MAX_ALLOC_PCT else RED
        self.lbl_ram_pct.config(text=f"{pct:.1f}%", fg=col)
        self.lbl_ram_size.config(text=f"{ri['used_mb']} MB / {ri['total_mb']} MB")
        self.real_bar.delete("all")
        w = max(self.real_bar.winfo_width(), 400)
        self.real_bar.create_rectangle(0,0,w,30, fill="#0d1a2e", outline="")
        fill_x = int(w * pct / 100)
        self.real_bar.create_rectangle(2,2,fill_x,28, fill=col, outline="")
        self.real_bar.create_text(w//2,15, text=f"{pct:.1f}%", fill="white")

    def _upd_frames(self):
        ss = self.engine.sim_stats()
        self.lbl_sim_pct.config(text=f"{ss['pct']:.1f}%")
        self.lbl_sim_size.config(text=f"{ss['used_mb']} MB / {ss['total_mb']} MB")

        for i, (c, proc_l, pid_l, bits_l, state_l, size_l) in enumerate(self._fw):
            frame = self.engine.frames[i]
            if frame.is_free:
                c.config(bg=BG)
                proc_l.config(text="---", fg=DIM, bg=BG)
                pid_l.config(text="LIBRE", fg="#2c3e50", bg=BG)
                bits_l.config(text="", bg=BG)
                state_l.config(text="", bg=BG)
                size_l.config(text="0 MB", fg=DIM, bg=BG)
            else:
                page = self.engine.page_table[frame.page_id]
                proc, color = get_process_from_page(frame.page_id)
                active = (frame.page_id == self.engine.last_page_id)
                in_tlb = self.engine.is_page_in_tlb(frame.page_id)
                bg = NRU_COLORS[page.nru_class] if active else "#1c2d3e"
                
                c.config(bg=bg)
                proc_l.config(text=f"Proc {proc}", fg=color, bg=bg)
                pid_l.config(text=f"P{frame.page_id:02d}", fg=FG, bg=bg)
                
                # Mostrar bits R y M
                bits_l.config(text=f"R={page.reference_bit} M={page.dirty_bit}", 
                             fg=YELLOW, bg=bg)
                
                # Mostrar estado (si está en TLB además de RAM)
                if in_tlb:
                    state_l.config(text="TLB+RAM", fg=PURPLE, bg=bg, font=("Consolas", 7, "bold"))
                else:
                    state_l.config(text="RAM", fg=GREEN, bg=bg, font=("Consolas", 7, "bold"))
                
                # Tamaño
                size_l.config(text=f"{PAGE_SIZE_MB} MB", fg=FG, bg=bg)

    def _upd_table(self):
        for row in self.tree.get_children():
            self.tree.delete(row)
        context_active = (time.time() - self.engine.context_switch_time) < (CONTEXT_HIGHLIGHT_TIME / 1000)
        
        for pid, p in self.engine.page_table.items():
            proc, _ = get_process_from_page(pid)
            in_tlb = self.engine.is_page_in_tlb(pid)
            
            # Determinar estado y color
            if in_tlb:
                estado = "TLB+RAM"
                estado_tag = "tlb"
            elif p.presence_bit == 1:
                estado = "RAM"
                estado_tag = "ram"
            else:
                estado = "HDD"
                estado_tag = "hdd"
            
            # Tag base para color de fondo
            tag = f"c{p.nru_class}" if p.presence_bit else ""
            if pid == self.engine.last_page_id: 
                tag = "hit"
            if pid == self.engine.last_evicted: 
                tag = "replace"
            if context_active and proc == self.engine.current_process:
                tag = "context"
            
            # Mostrar los bits
            p_display = "1 ✓" if p.presence_bit == 1 else "0 ✗"
            a_display = "1 ✓" if p.access_bit == 1 else "0 ✗"
            m_display = "1 💾" if p.dirty_bit == 1 else "0 ✗"
            r_display = "1 ●" if p.reference_bit == 1 else "0 ✗"
            
            # Insertar fila con tags combinados
            item = self.tree.insert("", tk.END,
                values=(f"P{pid:02d}", proc,
                       p.frame_number if p.frame_number is not None else "---",
                       p_display, a_display, m_display, r_display,
                       estado, f"C{p.nru_class}" if p.presence_bit else "-",
                       p.page_table_entry_address),
                tags=(tag, estado_tag))

    def _upd_mmu(self):
        e = self.engine
        
        # Actualizar PTBR
        self.ptbr_value.config(text=e.current_pte_address)
        
        # Actualizar información de la página actual
        page_id = e.last_page_id if e.last_page_id is not None else 0
        proc, _ = get_process_from_page(page_id)
        page = e.page_table[page_id]
        in_tlb = e.is_page_in_tlb(page_id)
        estado = page.get_location(in_tlb)
        
        self.current_page_info.config(
            text=f"Página actual: {page_id} | Proceso {proc} | Estado: {estado} | PTE: {e.current_pte_address}")
        
        # Actualizar proceso activo
        self.proc_active.config(text=f"Proceso {e.current_process} activo",
                                fg=PROCESS_COLORS.get(e.current_process, "#ffffff"))
        
        # Actualizar MMU
        self._mmu["op"].config(text=e.mmu_op)
        self._mmu["proc"].config(text=e.mmu_proc)
        self._mmu["virt"].config(text=e.mmu_virt)
        self._mmu["phys"].config(text=e.mmu_phys or "---")
        self._mmu["tlb"].config(text=e.mmu_tlb)
        self._mmu["res"].config(text=e.mmu_result)

        # TLB
        valid = [x for x in e.tlb if x.valid]
        for i, lbl in enumerate(self._tlb_lbls):
            if i < len(valid):
                t = valid[i]
                proc, _ = get_process_from_page(t.page_id)
                lbl.config(text=f"  [{i}] P{t.page_id:02d} [{proc}] → M{t.frame_id}",
                          fg=PURPLE)
            else:
                lbl.config(text=f"  [{i}] vacío", fg=DIM)

    def _upd_stats(self):
        e = self.engine
        s = e.sim_stats()
        self._stat["hits"].config(text=str(e.page_hits))
        self._stat["faults"].config(text=str(e.page_faults))
        self._stat["hrate"].config(text=f"{s['hit_rate']:.1f}%")
        self._stat["tlbh"].config(text=str(e.tlb_hits))
        self._stat["rep"].config(text=str(e.replacements))
        self._stat["disk"].config(text=str(e.disk_writes))
        self._stat["context"].config(text=str(e.context_switches))
        self._stat["total"].config(text=str(e.total))

        proc_stats = e.get_process_pages()
        for proc, label in self._proc_stats:
            if proc in proc_stats:
                pages = proc_stats[proc]["pages_in_ram"]
                total = proc_stats[proc]["total_pages"]
                label.config(text=f"{pages}/{total}", 
                           fg=PROCESS_COLORS[proc] if pages > 0 else DIM)

    def _upd_log(self):
        if len(self.engine.event_log) == self._log_n:
            return
        new = self.engine.event_log[self._log_n:]
        self._log_n = len(self.engine.event_log)
        self.log_txt.config(state=tk.NORMAL)
        for typ, msg in new:
            self.log_txt.insert(tk.END, msg + "\n", typ)
        self.log_txt.see(tk.END)
        self.log_txt.config(state=tk.DISABLED)

    def _check_context_timeout(self):
        """Limpia el resaltado de cambio de contexto después del tiempo"""
        if time.time() - self.engine.context_switch_time > (CONTEXT_HIGHLIGHT_TIME / 1000):
            if self.engine.context_switch_active:
                self.engine.context_switch_active = False
                self._refresh()
        self.after(100, self._check_context_timeout)

    # ─── Acciones ────────────────────────────────────────
    def _set_busy(self, busy):
        self._busy = busy
        self.lbl_busy.config(text="⏳ Asignando RAM..." if busy else "✓ Listo")

    def _run_access(self, pid, write):
        if self._busy: return
        self._set_busy(True)
        threading.Thread(target=lambda: self._do_access(pid, write), daemon=True).start()

    def _do_access(self, pid, write):
        self.engine.access(pid, write)
        self.after(0, self._on_done)

    def _on_done(self):
        self._refresh()
        self._set_busy(False)

    def _access(self):
        try:
            pid = int(self.page_var.get())
            if 0 <= pid < NUM_PAGES:
                self._run_access(pid, self.write_var.get())
        except: pass

    def _access_rand(self):
        pid = random.randint(0, NUM_PAGES-1)
        write = random.random() < 0.3
        self.page_var.set(str(pid))
        self.write_var.set(write)
        self._run_access(pid, write)

    def _toggle_auto(self):
        self.auto_on = not self.auto_on
        self._btn_auto.config(text="■ Stop" if self.auto_on else "▶ Auto")
        if self.auto_on:
            self._auto_loop()

    def _auto_loop(self):
        if not self.auto_on: return
        if not self._busy:
            self._access_rand()
        self.after(self.speed_var.get(), self._auto_loop)

    def _do_reset(self):
        self.engine.clock_reset()
        self._refresh()

    def _reinit(self):
        self.auto_on = False
        self._btn_auto.config(text="▶ Auto")
        old = self.engine
        self.engine = NRUEngine()
        self._log_n = 0
        self.log_txt.config(state=tk.NORMAL)
        self.log_txt.delete("1.0", tk.END)
        self.log_txt.config(state=tk.DISABLED)
        threading.Thread(target=old.cleanup, daemon=True).start()
        self._refresh()

    def _poll_ram(self):
        def worker():
            info = get_ram_info()
            self.after(0, lambda: self._on_ram(info))
        threading.Thread(target=worker, daemon=True).start()

    def _on_ram(self, info):
        self._ram_info = info
        self._upd_ram()
        self.after(POLL_MS, self._poll_ram)

    def _clock_tick(self):
        self.engine.clock_reset()
        self._upd_log()
        self.after(CLOCK_PERIOD, self._clock_tick)

    def _close(self):
        self.auto_on = False
        threading.Thread(target=self.engine.cleanup, daemon=True).start()
        self.after(600, self.destroy)


if __name__ == "__main__":
    app = App()
    app.mainloop()
