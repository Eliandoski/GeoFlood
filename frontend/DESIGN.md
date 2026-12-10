---
name: GeoFlood-AI
description: Consulta pública de susceptibilidad a inundaciones en Esmeraldas, con aspecto de servicio público.
colors:
  plano: "#00644B"
  plano-700: "#004C39"
  ink: "#101716"
  muted: "#47524F"
  paper: "#FFFFFF"
  wash: "#F1F3F2"
  line: "#C3CBC8"
  warn: "#FFD84D"
  mark: "#C7321F"
typography:
  headline:
    fontFamily: "Atkinson Hyperlegible Next, system-ui, sans-serif"
    fontSize: "2.25rem"
    fontWeight: 800
    lineHeight: 1.15
    letterSpacing: "-0.015em"
  body:
    fontFamily: "Atkinson Hyperlegible Next, system-ui, sans-serif"
    fontSize: "1.0625rem"
    lineHeight: 1.5
  data:
    fontFamily: "Atkinson Hyperlegible Mono, ui-monospace, monospace"
rounded:
  sm: "2px"
  DEFAULT: "4px"
components:
  button-primary:
    backgroundColor: "{colors.plano}"
    textColor: "{colors.paper}"
    rounded: "{rounded.DEFAULT}"
    height: "48px"
  button-primary-hover:
    backgroundColor: "{colors.plano-700}"
  button-secondary:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.DEFAULT}"
    height: "48px"
---

# Design System: GeoFlood-AI

## Overview

**Creative North Star: "Servicio público"**

Quien llega quiere saber algo de su calle, casi siempre desde el teléfono. El mapa va primero, las palabras son llanas y las advertencias se ven sin buscarlas. Nada decora: cada color y cada borde dicen algo.

- Mapa como protagonista; leyenda y lectura del punto junto a él.
- Superficies planas, esquinas casi rectas, bordes de tinta.
- La condición «preliminar» siempre visible mientras el modelo no se acepte.

## Colors

- **Verde esmeralda** (`plano`): acciones, enlaces y elemento activo.
- **Tinta** (`ink`): texto, cabecera, pie y bordes fuertes.
- **Blanco y gris claro** (`paper`, `wash`): fondo y franjas secundarias.
- **Amarillo** (`warn`): advertencia de mapa preliminar y halo de foco.
- **Rojo** (`mark`): errores.

Las cinco clases del mapa son una rampa de un solo azul, de claro a oscuro. Los colores llegan con el mapa publicado; no se usan en la interfaz para otra cosa.

**La regla del color con significado.** El verde se toca, el amarillo advierte, el azul es dato.

## Typography

Atkinson Hyperlegible Next, autoalojada, elegida por legibilidad; su variante Mono para direcciones y código. Títulos en peso 800; cuerpo de 17 px; campos de 16 px como mínimo. Sin antetítulos sobre los encabezados.

## Layout

Visor: en pantallas anchas, columna de consulta a la izquierda y mapa fijo a pantalla completa; en teléfono, título, botón, mapa, lectura y leyenda en ese orden. Panel técnico: columna de los seis módulos (18rem) y contenido de hasta 56rem; en teléfono la columna pasa a un menú «Módulos». Sin desplazamiento horizontal.

## Elevation & Depth

Sin sombras. La jerarquía sale de bordes y fondos: 2px de tinta para lo importante, 1px `line` para separar.

## Shapes

Radio de 4px (2px en insignias). Leyenda y escala en bloques rectangulares.

## Components

- **Botones:** alto mínimo 48px, texto en negrita; primario verde, secundario con borde de tinta.
- **Campos:** borde de 2px en tinta; error en rojo con texto.
- **Foco:** contorno de tinta con halo amarillo; dentro del mapa, marco interior de tinta.
- **Lectura del punto:** nombre del nivel grande, «nivel N de 5», escala de cinco pasos y una frase que lo explica.
- **Navegación por módulos:** número en cuadro, nombre y enlaces; el módulo activo en verde.

## Do's and Don'ts

- **Do** escribir para vecinos primero y poner el término técnico después.
- **Do** acompañar cada color de clase con su nombre y número.
- **Don't** mostrar un nivel sin decir que es preliminar cuando el modelo no está aceptado.
- **Don't** presentar la susceptibilidad como alerta o pronóstico.
- **Don't** usar sombras, degradados ni franjas de color en un solo lado.
