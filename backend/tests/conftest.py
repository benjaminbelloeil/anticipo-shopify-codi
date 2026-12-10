import sys
from pathlib import Path

# En Lambda, la carpeta backend/ es la raíz del paquete; replicamos eso aquí.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
