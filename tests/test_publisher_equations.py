def test_structured_formula_preserves_division_subscripts_and_exponents(tmp_path):
    from app.document_processing.extractors import DocumentExtractor
    file = tmp_path / "paper.xml"
    file.write_text("""
    <article xmlns:mml="http://www.w3.org/1998/Math/MathML"><p>Source equation.
    <mml:math><mml:mrow><mml:mi>Q</mml:mi><mml:mo>=</mml:mo>
    <mml:mfrac><mml:mn>2</mml:mn><mml:mn>3</mml:mn></mml:mfrac>
    <mml:msqrt><mml:mn>2</mml:mn><mml:mi>g</mml:mi></mml:msqrt>
    <mml:msub><mml:mi>C</mml:mi><mml:mi>d</mml:mi></mml:msub>
    <mml:mi>L</mml:mi>
    <mml:msubsup><mml:mi>H</mml:mi><mml:mi>T</mml:mi>
    <mml:mrow><mml:mn>3</mml:mn><mml:mo>/</mml:mo><mml:mn>2</mml:mn></mml:mrow>
    </mml:msubsup>
    </mml:mrow></mml:math></p></article>
    """, encoding="utf-8")
    text = DocumentExtractor.extract_from_html(file).text
    assert "Q=(2/3)*sqrt(2*g)*C_d*L*H_T**(3/2)" in text

def test_rational_exponent_retains_output_dimensions():
    from app.reasoning.applicability import _eval_pint_dimensionality
    from app.reasoning.units import parse_unit
    result = _eval_pint_dimensionality("(2/3)*sqrt(2*g)*C_d*L*H_T**(3/2)",
        {"g": "m/s**2", "C_d": "dimensionless", "L": "m", "H_T": "m"})
    assert result.dimensionality == parse_unit("m**3/s").dimensionality

def test_publisher_equation_evidence_preserves_exact_definitions():
    from app.agents.knowledge_validator import _publisher_equation_passage

    definition = "Q=A*v where Q is discharge, A is cross-sectional area, and v is velocity"
    source = "Equation 2. [Source equation] " + definition + ". The test measured the resulting flow."
    assert _publisher_equation_passage("Q=A*v", source) == definition
    assert _publisher_equation_passage("Q=A+v", source) is None
