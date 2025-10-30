import streamlit as st
import json
from langchain_openai import ChatOpenAI
from langchain.prompts import ChatPromptTemplate
from langchain.schema.output_parser import StrOutputParser
from services.billing_service import load_plan, get_all_plans, query_invoices, fx_convert, get_credit_memos

def analizar_acciones_correctivas(plan_data, facturas_convertidas):
    """
    Analiza y propone acciones correctivas: make-good invoice, credit memo, o plan amendment
    
    Args:
        plan_data: Datos del plan
        facturas_convertidas: Facturas procesadas y convertidas
    
    Returns:
        Dict: Diccionario con todas las propuestas de acciones correctivas
    """
    # Cargar credit memos existentes
    credit_memos_existentes = get_credit_memos({"plan_id": plan_data.get("plan_id")})
    
    # Configurar el modelo
    modelo = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.1  # Más conservador para análisis financiero
    )
    
    # Crear el prompt template para análisis integral
    template = """
    Eres un analista financiero experto en detectar revenue leakage y proponer acciones correctivas.
    
    Analiza el plan de facturación y sus facturas para proponer acciones correctivas según estos criterios:
    
    TIPOS DE ACCIONES CORRECTIVAS:
    
    1. **MAKE-GOOD INVOICE**: Nueva factura para recuperar ingresos perdidos
       - Facturas faltantes según cadencia del plan
       - Subfacturación (underbilling)
       - Períodos sin facturar
       
    2. **CREDIT MEMO**: Factura negativa para reducir lo que debe el cliente
       - Sobrefacturación (overbilling)
       - Errores de precios
       - Conversiones de moneda incorrectas
       
    3. **PLAN AMENDMENT**: Actualización del contrato/plan
       - Cambios en valor total del plan
       - Modificaciones en cadencia de facturación
       - Nuevos entitlements o servicios
       - Correcciones de términos contractuales
    
    EJEMPLOS:
    
    Make-good Invoice:
    - Falta factura de septiembre → nueva factura de $8,000 USD
    
    Credit Memo:
    - Overbilled €25,000 → $27,000 → credit memo de $2,000 USD
    
    Plan Amendment:
    - Upgrade plan de $90,000 → $100,000
    - Agregar "Premium Support"
    
    DATOS DEL PLAN:
    {plan_data}
    
    FACTURAS PROCESADAS:
    {facturas_data}
    
    CREDIT MEMOS EXISTENTES:
    {credit_memos_existentes}
    
    INSTRUCCIONES:
    1. Analiza la cadencia esperada vs facturas reales
    2. Detecta períodos faltantes, overbilling, underbilling
    3. Calcula montos exactos y fechas
    4. Propón SOLO acciones que sean realmente necesarias
    
    RESPONDE ÚNICAMENTE con este JSON structure:
    
    {{
        "make_good_invoices": [
            {{
                "invoice_id": "I-XXXX",
                "plan_id": "plan_id",
                "amount": monto_numerico,
                "currency": "moneda",
                "issue_date": "YYYY-MM-DD",
                "due_date": "YYYY-MM-DD", 
                "description": "descripción",
                "reason": "razón_específica"
            }}
        ],
        "credit_memos": [
            {{
                "memo_id": "M-XXX",
                "plan_id": "plan_id",
                "invoice_id": "invoice_afectado",
                "amount": monto_numerico,
                "currency": "moneda",
                "issue_date": "YYYY-MM-DD",
                "reason": "razón_específica"
            }}
        ],
        "plan_amendments": [
            {{
                "amendment_id": "A-XXX",
                "original_plan_id": "plan_id_original",
                "new_plan_id": "plan_id_nuevo",
                "effective_date": "YYYY-MM-DD",
                "changes": {{
                    "total_value": nuevo_valor,
                    "cadence": "nueva_cadencia",
                    "currency": "moneda",
                    "entitlements": ["lista", "entitlements"]
                }},
                "reason": "razón_específica"
            }}
        ],
        "summary": {{
            "total_revenue_leakage": monto_total_perdido,
            "total_recovery_potential": monto_total_recuperable,
            "priority_actions": ["lista", "de", "acciones", "prioritarias"]
        }}
    }}
    
    NO agregues texto adicional, solo el JSON.
    """
    
    prompt = ChatPromptTemplate.from_template(template)
    output_parser = StrOutputParser()
    
    # Crear la cadena
    cadena = prompt | modelo | output_parser
    
    # Preparar datos para el análisis
    plan_json = json.dumps(plan_data, indent=2, ensure_ascii=False)
    facturas_json = json.dumps(facturas_convertidas, indent=2, ensure_ascii=False)
    credit_memos_json = json.dumps(credit_memos_existentes, indent=2, ensure_ascii=False)
    
    try:
        # Ejecutar el análisis
        resultado = cadena.invoke({
            "plan_data": plan_json,
            "facturas_data": facturas_json,
            "credit_memos_existentes": credit_memos_json
        })
        
        # Intentar parsear el JSON de respuesta
        try:
            acciones_propuestas = json.loads(resultado.strip())
            if isinstance(acciones_propuestas, dict):
                return acciones_propuestas
            else:
                return {
                    "make_good_invoices": [],
                    "credit_memos": [],
                    "plan_amendments": [],
                    "summary": {
                        "total_revenue_leakage": 0,
                        "total_recovery_potential": 0,
                        "priority_actions": []
                    }
                }
        except json.JSONDecodeError:
            print(f"Error parsing JSON response: {resultado}")
            return {
                "make_good_invoices": [],
                "credit_memos": [],
                "plan_amendments": [],
                "summary": {
                    "total_revenue_leakage": 0,
                    "total_recovery_potential": 0,
                    "priority_actions": []
                }
            }
            
    except Exception as e:
        print(f"Error en análisis de acciones correctivas: {str(e)}")
        return {
            "make_good_invoices": [],
            "credit_memos": [],
            "plan_amendments": [],
            "summary": {
                "total_revenue_leakage": 0,
                "total_recovery_potential": 0,
                "priority_actions": []
            }
        }

def procesar_facturas_con_conversion(plan_data):
    """
    Procesa las facturas del plan y convierte monedas si es necesario
    
    Args:
        plan_data: Datos del plan seleccionado
    
    Returns:
        tuple: (facturas_convertidas, moneda_plan, total_facturado, resumen_conversion)
    """
    plan_id = plan_data.get("plan_id")
    plan_currency = plan_data.get("currency", "USD")
    customer_name = plan_data.get("customer_name")
    start_date = plan_data.get("start_date", "2025-01-01")
    
    # Buscar facturas por plan_id
    facturas_plan = query_invoices({"plan_id": plan_id})
    
    # Buscar facturas por customer_name y fecha (siempre hacer esta búsqueda también)
    facturas_customer = []
    if customer_name:
        facturas_customer = query_invoices({
            "customer_name": customer_name,
            "date_from": start_date
        })
    
    # También buscar facturas huérfanas del mismo cliente (sin plan_id)
    facturas_huerfanas = []
    if customer_name:
        todas_facturas = query_invoices()
        facturas_huerfanas = [
            f for f in todas_facturas 
            if f.get("customer_name") == customer_name and not f.get("plan_id")
        ]
    
    # Combinar las facturas evitando duplicados
    facturas_combinadas = []
    facturas_ids_encontrados = set()
    
    # Agregar facturas por plan_id
    for factura in facturas_plan:
        invoice_id = factura.get("invoice_id")
        if invoice_id not in facturas_ids_encontrados:
            facturas_combinadas.append(factura)
            facturas_ids_encontrados.add(invoice_id)
    
    # Agregar facturas por customer_name que no estén ya incluidas
    for factura in facturas_customer:
        invoice_id = factura.get("invoice_id")
        if invoice_id not in facturas_ids_encontrados:
            facturas_combinadas.append(factura)
            facturas_ids_encontrados.add(invoice_id)
    
    # Agregar facturas huérfanas del mismo cliente
    for factura in facturas_huerfanas:
        invoice_id = factura.get("invoice_id")
        if invoice_id not in facturas_ids_encontrados:
            facturas_combinadas.append(factura)
            facturas_ids_encontrados.add(invoice_id)
    
    facturas = facturas_combinadas
    
    # Determinar el tipo de búsqueda realizada
    if facturas_plan and facturas_customer and facturas_huerfanas:
        busqueda_tipo = "plan_id + customer_name + huérfanas (completo)"
    elif facturas_plan and facturas_customer:
        busqueda_tipo = "plan_id + customer_name (combinado)"
    elif facturas_plan and facturas_huerfanas:
        busqueda_tipo = "plan_id + huérfanas"
    elif facturas_customer and facturas_huerfanas:
        busqueda_tipo = "customer_name + huérfanas"
    elif facturas_plan:
        busqueda_tipo = "plan_id"
    elif facturas_customer:
        busqueda_tipo = "customer_name + fecha"
    elif facturas_huerfanas:
        busqueda_tipo = "solo huérfanas"
    else:
        busqueda_tipo = "sin resultados"
    
    facturas_convertidas = []
    resumen_conversion = {
        "conversiones_realizadas": 0,
        "facturas_originales": len(facturas),
        "monedas_encontradas": set(),
        "total_original": {},
        "total_convertido": 0,
        "busqueda_tipo": busqueda_tipo,
        "plan_start_date": start_date
    }
    
    for factura in facturas:
        factura_currency = factura.get("currency", "USD")
        amount = factura.get("amount_invoiced", 0)
        issue_date = factura.get("issue_date", "2025-01-01")
        
        # Agregar moneda encontrada al resumen
        resumen_conversion["monedas_encontradas"].add(factura_currency)
        
        # Agregar al total original por moneda
        if factura_currency not in resumen_conversion["total_original"]:
            resumen_conversion["total_original"][factura_currency] = 0
        resumen_conversion["total_original"][factura_currency] += amount
        
        # Crear copia de la factura
        factura_convertida = factura.copy()
        
        # Convertir moneda si es necesario
        if factura_currency != plan_currency:
            amount_convertido = fx_convert(amount, factura_currency, plan_currency, issue_date)
            factura_convertida["amount_invoiced_original"] = amount
            factura_convertida["currency_original"] = factura_currency
            factura_convertida["amount_invoiced"] = amount_convertido
            factura_convertida["currency"] = plan_currency
            factura_convertida["conversion_rate"] = amount_convertido / amount if amount > 0 else 1
            factura_convertida["converted"] = True
            resumen_conversion["conversiones_realizadas"] += 1
        else:
            factura_convertida["converted"] = False
        
        facturas_convertidas.append(factura_convertida)
        resumen_conversion["total_convertido"] += factura_convertida["amount_invoiced"]
    
    return facturas_convertidas, plan_currency, resumen_conversion["total_convertido"], resumen_conversion

def crear_cadena_analisis_plan():
    """Crea la cadena de análisis de plan con LangChain"""
    
    # Configurar el modelo
    modelo = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.2
    )
    
    # Crear el prompt template
    template = """
    Eres un analista financiero experto en detectar problemas de facturación y pérdidas de ingresos.
    
    Analiza el siguiente plan de facturación y proporciona un análisis detallado:
    
    DATOS DEL PLAN:
    {plan_data}
    
    Tu análisis debe incluir:
    1. **Resumen del Plan**: Información clave del cliente y contrato
    2. **Análisis de Cadencia**: Evaluación de la frecuencia de facturación
    3. **Proyección de Ingresos**: Cálculo de ingresos esperados mensuales/anuales
    4. **Puntos de Atención**: Posibles riesgos o anomalías a investigar
    5. **Próximos Pasos**: Recomendaciones de seguimiento
    
    Sé específico con números y fechas. Si detectas algo inusual o que requiere atención, destácalo claramente.
    """
    
    prompt = ChatPromptTemplate.from_template(template)
    output_parser = StrOutputParser()
    
    # Crear la cadena
    cadena = prompt | modelo | output_parser
    
    return cadena

def main():
    """Función principal de la aplicación Revenue Leakage Agent"""
    
    st.set_page_config(
        page_title="Revenue Leakage Agent",
        page_icon="💰",
        layout="wide",
        initial_sidebar_state="expanded"
    )
    
    st.title("💰 Revenue Leakage Agent")
    st.markdown("""
    **Agente de IA para detección de pérdidas de ingresos y análisis de facturación**
    
    Este sistema utiliza inteligencia artificial para:
    - Analizar planes de facturación detalladamente
    - Detectar posibles pérdidas de ingresos
    - Proporcionar recomendaciones de acciones correctivas
    - Investigar anomalías entre contratos e invoices
    """)
    
    st.divider()
    
    # Sidebar para selección de plan
    with st.sidebar:
        st.header("🔍 Selección de Plan")
        
        # Obtener todos los planes disponibles
        todos_los_planes = get_all_plans()
        
        if todos_los_planes:
            # Crear opciones para el selectbox
            opciones_planes = [
                f"{plan['plan_id']} - {plan['customer_name']}"
                for plan in todos_los_planes
            ]
            
            # Selectbox para elegir plan
            plan_seleccionado = st.selectbox(
                "Selecciona un plan:",
                opciones_planes,
                index=0  # Por defecto el primer plan
            )
            
            # Extraer el plan_id seleccionado
            plan_id_seleccionado = plan_seleccionado.split(" - ")[0]
            
            st.info(f"Plan seleccionado: **{plan_id_seleccionado}**")
        else:
            st.error("No se pudieron cargar los planes")
            plan_id_seleccionado = None
        
        # También permitir entrada manual
        st.markdown("---")
        st.subheader("📝 Entrada Manual")
        plan_id_manual = st.text_input(
            "O ingresa un Plan ID manualmente:",
            placeholder="C-1001",
            help="Ingresa el ID del plan que quieres analizar"
        )
        
        if plan_id_manual:
            plan_id_seleccionado = plan_id_manual
    
    # Área principal
    col1, col2 = st.columns([1, 1], gap="large")
    
    with col1:
        st.header("📋 Datos del Plan")
        
        if plan_id_seleccionado:
            # Cargar los datos del plan
            plan_data = load_plan(plan_id_seleccionado)
            
            if plan_data:
                st.success(f"✅ Plan encontrado: {plan_id_seleccionado}")
                
                # Mostrar datos del plan en formato estructurado
                st.json(plan_data)
                
                # Botón para analizar
                if st.button("🔍 Analizar Plan con IA", type="primary", use_container_width=True):
                    st.session_state['analizar_plan'] = True
                    st.session_state['plan_data'] = plan_data
                    st.session_state['plan_id'] = plan_id_seleccionado
                
            else:
                st.error(f"❌ No se encontró el plan: {plan_id_seleccionado}")
                st.info("Verifica que el Plan ID sea correcto")
        else:
            st.info("👆 Selecciona un plan en la barra lateral para comenzar")
    
    with col2:
        st.header("💼 Facturas y Análisis")
        
        if plan_id_seleccionado and plan_data:
            # Procesar facturas con conversión
            with st.spinner("🔄 Procesando facturas y conversiones..."):
                facturas_convertidas, moneda_plan, total_convertido, resumen = procesar_facturas_con_conversion(plan_data)
            
            # Mostrar resumen de facturas
            st.subheader("📊 Resumen de Facturas")
            
            col_stats1, col_stats2, col_stats3 = st.columns(3)
            with col_stats1:
                st.metric("Total Facturas", resumen["facturas_originales"])
            with col_stats2:
                st.metric("Conversiones", resumen["conversiones_realizadas"])
            with col_stats3:
                st.metric(f"Total ({moneda_plan})", f"{total_convertido:,.2f}")
            
            # Mostrar información sobre el tipo de búsqueda realizada
            busqueda_info = {
                "plan_id": f"🎯 Facturas encontradas por Plan ID: **{plan_id_seleccionado}**",
                "customer_name + fecha": f"👤 Facturas encontradas por Cliente: **{plan_data.get('customer_name')}** desde **{resumen.get('plan_start_date')}**",
                "customer_name": f"👤 Facturas encontradas por Cliente: **{plan_data.get('customer_name')}** (todas las fechas)",
                "plan_id + customer_name (combinado)": f"🔗 Facturas encontradas por **Plan ID + Cliente** (búsqueda combinada)",
                "plan_id + customer_name + huérfanas (completo)": f"🔍 Búsqueda completa: **Plan ID + Cliente + Facturas Huérfanas**",
                "plan_id + huérfanas": f"🔗 Facturas por **Plan ID + Huérfanas del Cliente**",
                "customer_name + huérfanas": f"👤 Facturas por **Cliente + Huérfanas**",
                "solo huérfanas": f"⚠️ Solo se encontraron **Facturas Huérfanas** del cliente",
                "sin resultados": "❌ No se encontraron facturas"
            }
            
            st.info(busqueda_info.get(resumen.get("busqueda_tipo", "plan_id"), "🔍 Facturas encontradas"))
            
            # Mostrar monedas encontradas
            if len(resumen["monedas_encontradas"]) > 1:
                st.info(f"🌍 **Monedas encontradas:** {', '.join(resumen['monedas_encontradas'])}")
                
                # Mostrar totales originales por moneda
                st.write("**Totales originales por moneda:**")
                for moneda, total in resumen["total_original"].items():
                    st.write(f"- {moneda}: {total:,.2f}")
            
            # Mostrar tabla de facturas
            if facturas_convertidas:
                st.subheader("📋 Detalle de Facturas")
                
                # Separar facturas con y sin plan_id
                facturas_con_plan = [f for f in facturas_convertidas if f.get("plan_id")]
                facturas_huerfanas = [f for f in facturas_convertidas if not f.get("plan_id")]
                
                # Mostrar alerta si hay facturas huérfanas
                if facturas_huerfanas:
                    st.warning(f"⚠️ **Facturas Huérfanas Detectadas:** {len(facturas_huerfanas)} factura(s) sin plan_id")
                    
                    with st.expander("👁️ Ver Facturas Huérfanas"):
                        for factura in facturas_huerfanas:
                            st.error(f"🔴 **{factura.get('invoice_id')}** - {factura.get('customer_name')} - ${factura.get('amount_invoiced', 0):,.2f} {factura.get('currency')} - {factura.get('description', 'N/A')}")
                
                # Preparar datos para la tabla
                tabla_facturas = []
                for factura in facturas_convertidas:
                    # Marcar facturas huérfanas
                    plan_id_display = factura.get("plan_id", "")
                    if not plan_id_display:
                        plan_id_display = "❌ SIN PLAN"
                    
                    fila = {
                        "ID": factura.get("invoice_id", ""),
                        "Plan ID": plan_id_display,
                        "Cliente": factura.get("customer_name", ""),
                        "Fecha": factura.get("issue_date", ""),
                        "Monto": f"{factura.get('amount_invoiced', 0):,.2f}",
                        "Moneda": factura.get("currency", ""),
                        "Estado": factura.get("status", ""),
                        "Convertido": "✅" if factura.get("converted", False) else "➖"
                    }
                    
                    if factura.get("converted", False):
                        fila["Monto Original"] = f"{factura.get('amount_invoiced_original', 0):,.2f} {factura.get('currency_original', '')}"
                        fila["Tasa"] = f"{factura.get('conversion_rate', 1):.4f}"
                    else:
                        fila["Monto Original"] = "N/A"
                        fila["Tasa"] = "N/A"
                    
                    tabla_facturas.append(fila)
                
                st.dataframe(tabla_facturas, use_container_width=True)
                
                # Mostrar estadísticas
                if facturas_huerfanas:
                    st.info(f"""
                    📊 **Resumen de Facturas:**
                    - ✅ Facturas con Plan ID: {len(facturas_con_plan)}
                    - ❌ Facturas Huérfanas: {len(facturas_huerfanas)}
                    - 💰 Monto Total Huérfano: ${sum(f.get('amount_invoiced', 0) for f in facturas_huerfanas):,.2f}
                    """)
            
            
            # Botón para análisis con IA
            st.divider()
            if st.button("🤖 Generar Análisis con IA", type="primary", use_container_width=True):
                st.session_state['ejecutar_analisis_ia'] = True
                st.session_state['facturas_procesadas'] = facturas_convertidas
                st.session_state['resumen_conversion'] = resumen
            
            # Análisis de Acciones Correctivas
            st.divider()
            st.subheader("� Acciones Correctivas Propuestas")
            
            if st.button("🔍 Analizar y Proponer Acciones Correctivas", type="secondary", use_container_width=True):
                with st.spinner("🔄 Analizando revenue leakage y generando propuestas..."):
                    acciones_correctivas = analizar_acciones_correctivas(plan_data, facturas_convertidas)
                    st.session_state['acciones_correctivas'] = acciones_correctivas
            
            # Mostrar acciones correctivas propuestas
            if 'acciones_correctivas' in st.session_state:
                acciones = st.session_state['acciones_correctivas']
                
                # Mostrar resumen
                if 'summary' in acciones:
                    st.subheader("📊 Resumen del Análisis")
                    summary = acciones['summary']
                    
                    col1, col2 = st.columns(2)
                    with col1:
                        st.metric(
                            "Revenue Leakage Detectado", 
                            f"${summary.get('total_revenue_leakage', 0):,.2f}"
                        )
                    with col2:
                        st.metric(
                            "Potencial de Recuperación", 
                            f"${summary.get('total_recovery_potential', 0):,.2f}"
                        )
                    
                    if summary.get('priority_actions'):
                        st.info(f"🎯 **Acciones Prioritarias:** {', '.join(summary['priority_actions'])}")
                
                # 1. Make-Good Invoices
                st.subheader("📋 Make-Good Invoices")
                make_good_invoices = acciones.get('make_good_invoices', [])
                if make_good_invoices:
                    st.success(f"✅ Se proponen {len(make_good_invoices)} make-good invoice(s)")
                    
                    for i, invoice in enumerate(make_good_invoices):
                        with st.expander(f"📋 Make-Good Invoice {i+1}: {invoice.get('invoice_id', 'N/A')}"):
                            col1, col2 = st.columns(2)
                            
                            with col1:
                                st.write(f"**Plan ID:** {invoice.get('plan_id', 'N/A')}")
                                st.write(f"**Monto:** {invoice.get('amount', 0):,.2f} {invoice.get('currency', 'USD')}")
                                st.write(f"**Fecha Emisión:** {invoice.get('issue_date', 'N/A')}")
                            
                            with col2:
                                st.write(f"**Fecha Vencimiento:** {invoice.get('due_date', 'N/A')}")
                                st.write(f"**Descripción:** {invoice.get('description', 'N/A')}")
                                st.write(f"**Razón:** {invoice.get('reason', 'N/A')}")
                            
                            st.json(invoice)
                else:
                    st.info("ℹ️ No se detectaron make-good invoices necesarios")
                
                # 2. Credit Memos
                st.subheader("💳 Credit Memos")
                credit_memos = acciones.get('credit_memos', [])
                if credit_memos:
                    st.success(f"✅ Se proponen {len(credit_memos)} credit memo(s)")
                    
                    for i, memo in enumerate(credit_memos):
                        with st.expander(f"💳 Credit Memo {i+1}: {memo.get('memo_id', 'N/A')}"):
                            col1, col2 = st.columns(2)
                            
                            with col1:
                                st.write(f"**Plan ID:** {memo.get('plan_id', 'N/A')}")
                                st.write(f"**Invoice ID:** {memo.get('invoice_id', 'N/A')}")
                                st.write(f"**Fecha:** {memo.get('issue_date', 'N/A')}")
                            
                            with col2:
                                st.write(f"**Monto:** {memo.get('amount', 0):,.2f} {memo.get('currency', 'USD')}")
                                st.write(f"**Razón:** {memo.get('reason', 'N/A')}")
                            
                            st.json(memo)
                else:
                    st.info("ℹ️ No se detectaron credit memos necesarios")
                
                # 3. Plan Amendments
                st.subheader("📝 Plan Amendments")
                plan_amendments = acciones.get('plan_amendments', [])
                if plan_amendments:
                    st.success(f"✅ Se proponen {len(plan_amendments)} plan amendment(s)")
                    
                    for i, amendment in enumerate(plan_amendments):
                        with st.expander(f"📝 Plan Amendment {i+1}: {amendment.get('amendment_id', 'N/A')}"):
                            col1, col2 = st.columns(2)
                            
                            with col1:
                                st.write(f"**Plan Original:** {amendment.get('original_plan_id', 'N/A')}")
                                st.write(f"**Nuevo Plan:** {amendment.get('new_plan_id', 'N/A')}")
                                st.write(f"**Fecha Efectiva:** {amendment.get('effective_date', 'N/A')}")
                            
                            with col2:
                                st.write(f"**Razón:** {amendment.get('reason', 'N/A')}")
                                changes = amendment.get('changes', {})
                                if changes:
                                    st.write("**Cambios:**")
                                    for key, value in changes.items():
                                        st.write(f"- {key}: {value}")
                            
                            st.json(amendment)
                else:
                    st.info("ℹ️ No se detectaron plan amendments necesarios")
        
        # Análisis con IA
        if st.session_state.get('ejecutar_analisis_ia', False):
            plan_data = st.session_state.get('plan_data')
            facturas = st.session_state.get('facturas_procesadas', [])
            resumen = st.session_state.get('resumen_conversion', {})
            
            if plan_data and facturas:
                with st.spinner("🔄 Generando análisis con IA..."):
                    try:
                        # Crear datos combinados para el análisis
                        datos_analisis = {
                            "plan": plan_data,
                            "facturas": facturas[:5],  # Solo las primeras 5 para no sobrecargar
                            "resumen_facturas": {
                                "total_facturas": len(facturas),
                                "total_convertido": total_convertido,
                                "moneda_plan": moneda_plan,
                                "conversiones_realizadas": resumen.get("conversiones_realizadas", 0),
                                "monedas_encontradas": list(resumen.get("monedas_encontradas", [])),
                                "total_original_por_moneda": resumen.get("total_original", {})
                            }
                        }
                        
                        # Crear y ejecutar la cadena de análisis
                        cadena_analisis = crear_cadena_analisis_completo()
                        
                        # Formatear los datos para el prompt
                        datos_json = json.dumps(datos_analisis, indent=2, ensure_ascii=False)
                        
                        # Ejecutar el análisis
                        resultado = cadena_analisis.invoke({
                            "datos_completos": datos_json
                        })
                        
                        st.success("✅ Análisis completado")
                        st.markdown(resultado)
                        
                    except Exception as e:
                        st.error(f"❌ Error en el análisis: {str(e)}")
                        st.info("Verifica la configuración de OpenAI API Key")
        
        if not plan_id_seleccionado:
            st.info("""
            👆 **Instrucciones:**
            
            1. **Selecciona un plan** de facturación en la barra lateral
            2. **Revisa los datos** del plan en la columna izquierda
            3. **Analiza las facturas** - el sistema automáticamente:
               - Filtra facturas por plan
               - Convierte monedas diferentes a la del plan
               - Muestra resumen y detalle
            4. **Genera análisis con IA** para detectar anomalías
            
            **El análisis incluirá:**
            - Comparación entre plan y facturas reales
            - Detección de facturas faltantes o incorrectas
            - Análisis de conversiones de moneda
            - Recomendaciones de acciones correctivas
            """)

def crear_cadena_analisis_completo():
    """Crea la cadena de análisis completo con plan y facturas"""
    
    # Configurar el modelo
    modelo = ChatOpenAI(
        model="gpt-4o-mini",
        temperature=0.2
    )
    
    # Crear el prompt template actualizado
    template = """
    Eres un analista financiero experto en detectar problemas de facturación y pérdidas de ingresos.
    
    Analiza los siguientes datos del plan de facturación y sus facturas asociadas:
    
    DATOS COMPLETOS:
    {datos_completos}
    
    Tu análisis debe incluir:
    
    1. **Resumen Ejecutivo**: Vista general del plan y estado de facturación
    2. **Análisis de Concordancia**: Comparación entre plan esperado vs facturas reales
    3. **Detección de Anomalías**: 
       - Facturas faltantes según cadencia del plan
       - Montos incorrectos
       - Problemas de timing
    4. **Conversiones de Moneda**: Evaluación de las conversiones realizadas
    5. **Cálculo de Revenue Leakage**: Ingresos perdidos o en riesgo
    6. **Recomendaciones de Acciones**: 
       - Make-good invoices necesarios
       - Credit memos a considerar
       - Plan amendments requeridos
    
    Sé específico con números, fechas y montos. Destaca claramente cualquier pérdida de ingresos detectada.
    """
    
    prompt = ChatPromptTemplate.from_template(template)
    output_parser = StrOutputParser()
    
    # Crear la cadena
    cadena = prompt | modelo | output_parser
    
    return cadena

if __name__ == "__main__":
    main()