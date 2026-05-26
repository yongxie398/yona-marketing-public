from pathlib import Path

# Read the original schema
with open('supabase_ready_schema.sql', 'r', encoding='utf-8') as f:
    original_schema = f.read()

# Split the schema to isolate the RLS section
lines = original_schema.split('\n')
corrected_lines = []

in_problematic_policy = False
for line in lines:
    if 'user_tenants' in line:
        # Skip this problematic line
        continue
    elif 'RLS Policies for tenant isolation' in line:
        # Add corrected version of the policy
        corrected_lines.append(line)
        corrected_lines.append('-- These policies use Supabase Auth user metadata for tenant identification')
        corrected_lines.append('CREATE POLICY tenant_isolation_policy ON stores FOR ALL USING (')
        corrected_lines.append('    tenant_id = auth.uid()')
        corrected_lines.append(');')
        corrected_lines.append('')
        corrected_lines.append('CREATE POLICY tenant_isolation_policy ON customers FOR ALL USING (')
        corrected_lines.append('    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid())')
        corrected_lines.append(');')
        corrected_lines.append('')
        corrected_lines.append('CREATE POLICY tenant_isolation_policy ON events FOR ALL USING (')
        corrected_lines.append('    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid())')
        corrected_lines.append(');')
        corrected_lines.append('')
        corrected_lines.append('CREATE POLICY tenant_isolation_policy ON ai_contexts FOR ALL USING (')
        corrected_lines.append('    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid())')
        corrected_lines.append(');')
        corrected_lines.append('')
        corrected_lines.append('CREATE POLICY tenant_isolation_policy ON ai_decisions FOR ALL USING (')
        corrected_lines.append('    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid())')
        corrected_lines.append(');')
        corrected_lines.append('')
        corrected_lines.append('CREATE POLICY tenant_isolation_policy ON fatigue_state FOR ALL USING (')
        corrected_lines.append('    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid())')
        corrected_lines.append(');')
        corrected_lines.append('')
        corrected_lines.append('CREATE POLICY tenant_isolation_policy ON messages FOR ALL USING (')
        corrected_lines.append('    store_id IN (SELECT id FROM stores WHERE tenant_id = auth.uid())')
        corrected_lines.append(');')
        corrected_lines.append('')
    elif 'tenant_id = auth.uid() OR' in line or 'tenant_id IN (SELECT user_tenant_id FROM user_tenants' in line:
        # Skip these lines as they're part of problematic policies
        continue
    elif 'SELECT user_tenant_id FROM user_tenants' in line:
        # Skip this line too
        continue
    else:
        # Add non-problematic lines
        corrected_lines.append(line)

# Join the corrected lines
corrected_schema = '\n'.join(corrected_lines)

# Write the corrected schema
with open('supabase_ready_schema_corrected.sql', 'w', encoding='utf-8') as f:
    f.write(corrected_schema)

print('✅ Created corrected schema without user_tenants references: supabase_ready_schema_corrected.sql')
print('   This version should execute successfully in Supabase')