# Modelo Steiner Tree - Flujo Multicommodity

Contexto: Modelamiento basado en el flujo de costo minimo, como en este problema necesitamos crear un subgrafo que conecte todos los terminales, se interpretan los terminales como "sumideros" y uno de ellos como la "fuente", de tal forma que, al igual que en problema de flujo de costo minimo, exista un camino entre ellos dos. El flujo acá da un poco igual, es solo una herramienta para garantizar conectividad.

Por eso uno de los nodos terminales se escoge como "raiz" con flujo u "oferta" igual a la cantidad del resto de terminales, y luego las otras terminales son sumideros que todas exigen 1 de demanda (-1)

## 1. Conjuntos

- $V$: Conjunto de vértices.
- $E$: Conjunto de aristas no dirigidas.
- $T \subseteq V$: Conjunto de terminales.
- $A$: Conjunto de arcos dirigidos.
- $r \in T$: Terminal seleccionado como raíz.
- $K = T \setminus \{r\}$: Conjunto de commodities.

La representación dirigida de las aristas es:

$$
A = \{(i,j),(j,i):\{i,j\}\in E\}
$$

## 2. Parámetros

- $c_{\{i,j\}}$: Costo de seleccionar la arista $\{i,j\}\in E$.

- $m_i$ : Grado maximo del vertice $i \in V$.

## 3. Variables de decisión

**Selección de aristas:**

$$
x_{\{i,j\}} \in \{0,1\}
\qquad \forall \{i,j\}\in E
$$

**Flujo por commodity:**

$$
f_{ij}^{t}\geq 0
\qquad \forall (i,j)\in A,\ \forall t\in K
$$


## 4. Función objetivo

Minimizar el costo total de las aristas seleccionadas:

$$
\boxed{
\min Z =
\sum_{\{i,j\}\in E}
c_{\{i,j\}}x_{\{i,j\}}
}
$$

## 5. Restricciones

### 5.1. Conservación de flujo

Para cada commodity $t$, se debe enviar una unidad de flujo desde la raíz $r$ hasta el terminal $t$.

$$
\sum_{j:(j,i)\in A}f_{ji}^{t}
-
\sum_{j:(i,j)\in A}f_{ij}^{t}
=
\begin{cases}
-1 & \text{si } i=r,\\
1 & \text{si } i=t,\\
0 & \text{en otro caso}.
\end{cases}
$$

$$
\forall i\in V,\quad \forall t\in K
$$

### 5.2. Vinculación entre flujo y selección de aristas

El flujo solamente puede circular por aristas seleccionadas.

$$
f_{ij}^{t}\leq x_{\{i,j\}}
$$

$$
\forall (i,j)\in A,\quad \forall t\in K
$$

### 5.3 Grado máximo

Grado maximo por nodo.

$$
\sum_{i:\{i,j\}\in E} x_{ij} \le m_j
\qquad \forall j\in V
$$

### 5.4. Dominio de las variables

$$
x_{\{i,j\}\in\{0,1\}}
\qquad \forall \{i,j\}\in E
$$

$$
f_{ij}^{t}\geq 0
\qquad \forall (i,j)\in A,\quad \forall t\in K
$$
