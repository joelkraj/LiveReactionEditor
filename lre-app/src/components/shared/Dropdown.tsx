interface DropdownOption {
  value: string | number;
  label: string;
}

interface DropdownProps {
  label: string;
  value: string | number | null;
  options: DropdownOption[];
  onChange: (value: string | number) => void;
  placeholder?: string;
  disabled?: boolean;
}

export function Dropdown({
  label,
  value,
  options,
  onChange,
  placeholder = 'Select...',
  disabled = false,
}: DropdownProps) {
  return (
    <div className="dropdown-group">
      <label className="dropdown-label">{label}</label>
      <select
        className="dropdown-select"
        value={value ?? ''}
        onChange={(e) => {
          const val = e.target.value;
          // Try to parse as number if it looks like one
          const parsed = /^\d+$/.test(val) ? parseInt(val, 10) : val;
          onChange(parsed);
        }}
        disabled={disabled}
      >
        <option value="" disabled>
          {placeholder}
        </option>
        {options.map((opt) => (
          <option key={opt.value} value={opt.value}>
            {opt.label}
          </option>
        ))}
      </select>
    </div>
  );
}
