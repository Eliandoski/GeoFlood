---
name: GeoFlood-AI
description: La ciudad de Esmeraldas como una carta náutica donde cada vecino encuentra su barrio.
colors:
  plano: "#0B4F8A"
  senal: "#B8146C"
  senal-700: "#960F57"
  tierra: "#F4C85A"
  agua: "#8FD8D2"
  ink: "#0E1B2C"
  muted: "#3F4D63"
  paper: "#FFFFFF"
  wash: "#E9F4F4"
  line: "#B7CBD6"
  mark: "#C7321F"
typography:
  display:
    fontFamily: "Atkinson Hyperlegible Next, system-ui, sans-serif"
    fontSize: "3.75rem"
    fontWeight: 800
    lineHeight: 1.02
  headline:
    fontFamily: "Atkinson Hyperlegible Next, system-ui, sans-serif"
    fontSize: "2.75rem"
    fontWeight: 800
    lineHeight: 1.05
  body:
    fontFamily: "Atkinson Hyperlegible Next, system-ui, sans-serif"
    fontSize: "1.0625rem"
    lineHeight: 1.5
  data:
    fontFamily: "Atkinson Hyperlegible Mono, ui-monospace, monospace"
rounded:
  sm: "2px"
  DEFAULT: "4px"
  full: "9999px"
components:
  button-primary:
    backgroundColor: "{colors.senal}"
    textColor: "{colors.paper}"
    rounded: "{rounded.DEFAULT}"
    height: "48px"
  button-primary-hover:
    backgroundColor: "{colors.senal-700}"
  button-secondary:
    backgroundColor: "{colors.paper}"
    textColor: "{colors.ink}"
    rounded: "{rounded.DEFAULT}"
    height: "48px"
---

# Design System: GeoFlood-AI

## Overview

**Creative North Star: "Carta del río"**

La ciudad se presenta como una carta: tierra amarilla, agua turquesa y la susceptibilidad en cinco azules, como profundidades. La imagen principal es el propio mapa con datos reales. Las palabras siguen siendo llanas y la advertencia de «preliminar» se ve sin buscarla.

- Secciones a todo el ancho, cada una con su color.
- El mapa real y fotos de la ciudad con su crédito; nada de ilustraciones genéricas.
- Superficies planas, sin sombras.

## Colors

- **Magenta de señal** (`senal`): solo la acción principal.
- **Azul de carta** (`plano`): enlaces y estado activo en pantallas claras.
- **Tierra** (`tierra`): fondo de la carta, aviso de preliminar y módulo activo sobre tinta.
- **Agua** (`agua`): ríos, franjas de ayuda y texto secundario sobre tinta.
- **Tinta marina** (`ink`): texto, cabecera, pie y menú del panel.
- **Rojo** (`mark`): errores.

**La regla del color con significado.** El magenta se toca, el amarillo es tierra o advertencia, los cinco azules son dato.

## Typography

Atkinson Hyperlegible Next, autoalojada; Mono para direcciones y código. Títulos en peso 800 y grandes en la portada. Campos de 16 px como mínimo. Sin antetítulos.

## Layout

Portada: carta de borde a borde con la cartela a la derecha (en teléfono, carta arriba y cartela encima de su borde). Visor: columna de consulta y mapa fijo. Panel: menú de los seis módulos sobre tinta (18rem) y contenido de hasta 56rem; en teléfono, menú «Módulos». Sin desplazamiento horizontal.

## Elevation & Depth

Sin sombras. La profundidad la dan los campos de color y los bordes.

## Shapes

Radio de 4px; círculos para los pasos y números de la portada. Cartela de doble filete.

## Components

- **Cartela:** caja blanca con borde doble de 6px en tinta, para el mensaje principal y el ECU 911.
- **Botones:** 48px de alto; primario magenta, secundario con borde de tinta.
- **Escala de niveles:** bloques de color contiguos con nombre, número y significado.
- **Lectura del punto:** nivel grande, escala de cinco pasos y una frase.
- **Foco:** contorno de tinta con halo amarillo.

## Do's and Don'ts

- **Do** dibujar la imagen principal con datos reales y rehacerla si cambia el mapa publicado.
- **Do** acompañar cada color de clase con su nombre y número.
- **Do** citar autor y licencia de cada foto.
- **Don't** mostrar un nivel sin decir que es preliminar cuando el modelo no está aceptado.
- **Don't** presentar la susceptibilidad como alerta o pronóstico.
- **Don't** usar magenta para decorar.
