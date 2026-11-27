## **Formato STP – TreeFam**

| Sección          | Formato                                      | Descripción                                                                   |
| ---------------- | -------------------------------------------- | ----------------------------------------------------------------------------- |
| Header           | `33d32945 STP File, STP Format Version 1.00` | Identificador y versión del formato.                                          |
| `Comment`        | `Name "..."`                                 | Nombre de la instancia.                                                       |
|                  | `Creator "..."`                              | Autor o creador.                                                              |
|                  | `Remark "..."`                               | Descripción de la instancia.                                                  |
| `Graph`          | `Nodes n`                                    | Cantidad de vértices.                                                         |
|                  | `Edges m`                                    | Cantidad de aristas.                                                          |
|                  | `E u v w`                                    | Vértice origen, vértice destino y peso de la arista.                          |
| `Terminals`      | `Terminals k`                                | Cantidad de terminales.                                                       |
|                  | `T v`                                        | Identificador del vértice terminal.                                           |
| `MaximumDegrees` | `MD d`                                       | Grado máximo permitido para cada vértice, siguiendo el orden de los vértices. |

### **Ejemplo**

```
33d32945 STP File, STP Format Version 1.00

SECTION Comment
Name "TF101125, UBE2M"
Creator "S. Pape, F. Liers"
Remark "Phylogenetic Tree"
END

SECTION Graph
Nodes 4
Edges 6
E 1 2 100
E 1 3 200
E 1 4 150
E 2 3 120
E 2 4 180
E 3 4 90
END

SECTION Terminals
Terminals 2
T 1
T 2
END

SECTION MaximumDegrees
MD 1
MD 1
MD 3
MD 3
END
```

**Convención:** `u`, `v` y `w` representan los extremos y el peso de una arista; `v` identifica un terminal; `d` representa el grado máximo permitido.
