import {
  useCallback,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
} from 'react';
import { createPortal } from 'react-dom';
import { VscAdd, VscClose, VscIndent } from 'react-icons/vsc';
import { api } from './api/client';
import { useClickOutside } from './useClickOutside';

function alphabeticMarker(number) {
  let value = number;
  let marker = '';
  while (value > 0) {
    value -= 1;
    marker = String.fromCharCode(97 + (value % 26)) + marker;
    value = Math.floor(value / 26);
  }
  return marker;
}

function stepMarker(step, counters, markerStyles) {
  if (step.indent === 0) {
    return `${counters[0]}.`;
  }
  if (markerStyles[step.indent] === 'letters') {
    return `${alphabeticMarker(counters[step.indent])}.`;
  }
  return step.indent === 1 ? '•' : '◦';
}

export function serializeSteps(steps, markerStyles) {
  const counters = [0, 0, 0];
  return steps
    .map((step) => ({ ...step, text: step.text.trim() }))
    .filter((step) => step.text)
    .map((step) => {
      counters[step.indent] += 1;
      for (let level = step.indent + 1; level < counters.length; level += 1) {
        counters[level] = 0;
      }
      const marker = stepMarker(step, counters, markerStyles);
      return `${'    '.repeat(step.indent)}${marker} ${step.text}`;
    })
    .join('\n');
}

export function StepListEditor({ steps, setSteps, markerStyles, setMarkerStyles }) {
  const nextId = useRef(steps.length + 1);
  const inputRefs = useRef(new Map());

  const updateStep = (id, changes) => {
    setSteps((current) =>
      current.map((step) => (step.id === id ? { ...step, ...changes } : step)),
    );
  };

  const appendStep = (step) => {
    const newStep = {
      id: nextId.current,
      text: '',
      indent: step.indent,
    };
    nextId.current += 1;
    setSteps((current) => {
      const index = current.findIndex((item) => item.id === step.id);
      return [
        ...current.slice(0, index + 1),
        newStep,
        ...current.slice(index + 1),
      ];
    });
    window.requestAnimationFrame(() => inputRefs.current.get(newStep.id)?.focus());
  };

  const removeStep = (step) => {
    const removedIndex = steps.findIndex((item) => item.id === step.id);
    const remaining = steps.filter((item) => item.id !== step.id);
    let focusId;
    if (remaining.length > 0) {
      setSteps(remaining);
      focusId = remaining[Math.min(removedIndex, remaining.length - 1)].id;
    } else {
      focusId = nextId.current;
      nextId.current += 1;
      setSteps([{ id: focusId, text: '', indent: 0 }]);
    }

    window.requestAnimationFrame(() => {
      inputRefs.current.get(focusId)?.focus();
    });
  };

  const labels = [];
  const counters = [0, 0, 0];
  steps.forEach((step) => {
    counters[step.indent] += 1;
    for (let level = step.indent + 1; level < counters.length; level += 1) {
      counters[level] = 0;
    }
    labels.push(stepMarker(step, counters, markerStyles));
  });

  return (
    <section className="step-list-editor" aria-label="Test steps">
      <div className="step-list-heading">
        <div>
          <strong>Steps</strong>
          <p>Enter one action per line. Use indent controls for nested steps.</p>
        </div>
        <div className="step-marker-settings">
          <label>
            Level 2
            <select
              value={markerStyles[1]}
              onChange={(event) =>
                setMarkerStyles((current) => ({
                  ...current,
                  1: event.target.value,
                }))
              }
            >
              <option value="letters">Letters (a.)</option>
              <option value="bullets">Filled bullets (•)</option>
            </select>
          </label>
          <label>
            Level 3
            <select
              value={markerStyles[2]}
              onChange={(event) =>
                setMarkerStyles((current) => ({
                  ...current,
                  2: event.target.value,
                }))
              }
            >
              <option value="letters">Letters (a.)</option>
              <option value="bullets">Hollow bullets (◦)</option>
            </select>
          </label>
        </div>
      </div>
      <div className="step-list-rows">
        {steps.map((step, index) => (
          <div
            className="step-list-row"
            key={step.id}
            style={{ '--step-indent': step.indent }}
          >
            <div className="step-input-wrap">
              <div
                aria-hidden="true"
                className={`step-number-label step-marker-level-${step.indent}`}
              >
                {labels[index]}
              </div>
              <input
                ref={(element) => {
                  if (element) {
                    inputRefs.current.set(step.id, element);
                  } else {
                    inputRefs.current.delete(step.id);
                  }
                }}
                aria-label={`Step ${index + 1}`}
                value={step.text}
                onChange={(event) =>
                  updateStep(step.id, { text: event.target.value })
                }
                onKeyDown={(event) => {
                  if (event.key === 'Enter') {
                    event.preventDefault();
                    appendStep(step);
                  } else if (
                    event.key === 'Backspace' &&
                    !step.text.trim() &&
                    steps.length > 1
                  ) {
                    event.preventDefault();
                    removeStep(step);
                  }
                }}
              />
            </div>
            <div className="step-list-actions">
              <button
                aria-label={`Indent step ${index + 1}`}
                className="step-list-icon-button"
                type="button"
                disabled={step.indent >= 2}
                onClick={() =>
                  updateStep(step.id, { indent: Math.min(2, step.indent + 1) })
                }
              >
                <VscIndent aria-hidden="true" />
              </button>
              <button
                aria-label={`Decrease indent for step ${index + 1}`}
                className="step-list-icon-button step-list-indent-decrease"
                type="button"
                disabled={step.indent <= 0}
                onClick={() =>
                  updateStep(step.id, { indent: Math.max(0, step.indent - 1) })
                }
              >
                <VscIndent aria-hidden="true" />
              </button>
              <button
                aria-label={`Add step after step ${index + 1}`}
                className="step-list-add-button"
                type="button"
                onClick={() => appendStep(step)}
              >
                <VscAdd aria-hidden="true" />
              </button>
              <button
                aria-label={`Remove step ${index + 1}`}
                className="step-list-remove-button"
                type="button"
                onClick={() => removeStep(step)}
              >
                <VscClose aria-hidden="true" />
              </button>
            </div>
          </div>
        ))}
      </div>
    </section>
  );
}

async function loadPages(path) {
  const rows = [];
  let offset = 0;
  let page;
  do {
    page = await api.post(path, {
      queries: [{}],
      offset,
      limit: 500,
    });
    rows.push(...page);
    offset += page.length;
  } while (page.length === 500);
  return rows;
}

function mergeOptionsById(options, additions) {
  const merged = new Map(options.map((option) => [String(option.id), option]));
  additions.forEach((option) => merged.set(String(option.id), option));
  return [...merged.values()];
}

function SearchSelect({
  label,
  options,
  value,
  onChange,
  placeholder,
  allowNone = false,
}) {
  const listId = useId();
  const selected = options.find((option) => String(option.id) === value);
  const selectedLabel = selected?.label;
  const [text, setText] = useState(selected?.label || '');
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const selectRef = useRef(null);
  const closeSelect = useCallback(() => setOpen(false), []);
  useClickOutside(selectRef, open, closeSelect);

  useEffect(() => {
    if (selectedLabel !== undefined) {
      setText(selectedLabel);
    }
  }, [selected?.id, selectedLabel]);

  const matches = options.filter((option) =>
    option.label.toLocaleLowerCase().includes(text.trim().toLocaleLowerCase()),
  );
  const optionCount = matches.length + (allowNone ? 1 : 0);

  const selectOption = (index) => {
    if (allowNone && index === 0) {
      setText('None');
      onChange('');
    } else {
      const option = matches[index - (allowNone ? 1 : 0)];
      if (!option) {
        return;
      }
      setText(option.label);
      onChange(String(option.id));
    }
    setActiveIndex(-1);
    setOpen(false);
  };

  return (
    <div
      className="search-select"
      ref={selectRef}
      onBlur={(event) => {
        if (!event.currentTarget.contains(event.relatedTarget)) {
          setOpen(false);
          setActiveIndex(-1);
        }
      }}
    >
      <label className="wizard-field">
        {label}
        <input
          aria-autocomplete="list"
          aria-controls={listId}
          aria-activedescendant={
            open && activeIndex >= 0 ? `${listId}-option-${activeIndex}` : undefined
          }
          aria-expanded={open}
          autoComplete="off"
          placeholder={placeholder}
          role="combobox"
          value={text}
          onFocus={() => {
            setOpen(true);
            setActiveIndex(-1);
          }}
          onChange={(event) => {
            setText(event.target.value);
            onChange('');
            setActiveIndex(-1);
            setOpen(true);
          }}
          onKeyDown={(event) => {
            if (event.key === 'Escape') {
              setOpen(false);
              setActiveIndex(-1);
            } else if (event.key === 'ArrowDown' && optionCount > 0) {
              event.preventDefault();
              setOpen(true);
              setActiveIndex((current) =>
                current < optionCount - 1 ? current + 1 : 0,
              );
            } else if (event.key === 'ArrowUp' && optionCount > 0) {
              event.preventDefault();
              setOpen(true);
              setActiveIndex((current) =>
                current > 0 ? current - 1 : optionCount - 1,
              );
            } else if (event.key === 'Enter' && open) {
              const index =
                activeIndex >= 0
                  ? activeIndex
                  : matches.length === 1
                    ? (allowNone ? 1 : 0)
                    : -1;
              if (index >= 0) {
                event.preventDefault();
                selectOption(index);
              }
            }
          }}
        />
      </label>
      {open && (
        <div className="search-select-options" id={listId} role="listbox">
          {allowNone && (
            <button
              id={`${listId}-option-0`}
              type="button"
              role="option"
              aria-selected={
                activeIndex >= 0 ? activeIndex === 0 : !value
              }
              className={activeIndex === 0 ? 'active' : undefined}
              onMouseDown={(event) => event.preventDefault()}
              onClick={() => selectOption(0)}
            >
              None
            </button>
          )}
          {matches.map((option, index) => {
            const optionIndex = index + (allowNone ? 1 : 0);
            return (
              <button
                key={option.id}
                id={`${listId}-option-${optionIndex}`}
                type="button"
                role="option"
                aria-selected={
                  activeIndex >= 0
                    ? activeIndex === optionIndex
                    : String(option.id) === value
                }
                className={activeIndex === optionIndex ? 'active' : undefined}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => selectOption(optionIndex)}
              >
                <span>{option.label}</span>
                {option.description && <small>{option.description}</small>}
              </button>
            );
          })}
          {matches.length === 0 && !allowNone && (
            <p className="search-select-empty">No matches</p>
          )}
        </div>
      )}
    </div>
  );
}

function fieldType(schema) {
  const type = Array.isArray(schema.type)
    ? schema.type.find((item) => item !== 'null')
    : schema.type;
  return {
    type: type || 'string',
    nullable: Array.isArray(schema.type) && schema.type.includes('null'),
  };
}

function shapeFields(contract) {
  if (!contract || contract.type !== 'object' || !contract.properties) {
    return [];
  }
  const required = new Set(contract.required || []);
  return Object.entries(contract.properties).map(([name, schema]) => ({
    name,
    type: fieldType(schema).type,
    nullable: fieldType(schema).nullable,
    required: required.has(name),
    mutability: schema['x-mutability'] || 'mutable',
    enum: Array.isArray(schema.enum)
      ? schema.enum.filter((item) => item !== null).join(', ')
      : '',
  }));
}

function shapeContract(fields) {
  const properties = {};
  const required = [];
  fields.forEach((field) => {
    const name = field.name.trim();
    if (!name) {
      return;
    }
    const property = {
      type: field.nullable ? [field.type, 'null'] : field.type,
      'x-mutability': field.mutability,
    };
    if (field.enum.trim()) {
      property.enum = field.enum.split(',').map((item) => {
        const value = item.trim();
        if (field.type === 'number' || field.type === 'integer') {
          return Number(value);
        }
        if (field.type === 'boolean') {
          return value.toLocaleLowerCase() === 'true';
        }
        return value;
      });
      if (field.nullable) {
        property.enum.push(null);
      }
    }
    Object.defineProperty(properties, name, {
      value: property,
      enumerable: true,
      configurable: true,
      writable: true,
    });
    if (field.required) {
      required.push(name);
    }
  });
  return {
    type: 'object',
    properties,
    required,
    additionalProperties: false,
  };
}

function ShapeFields({ fields, setFields, readOnly = false }) {
  const update = (index, key, value) =>
    setFields((current) =>
      current.map((field, fieldIndex) =>
        fieldIndex === index ? { ...field, [key]: value } : field,
      ),
    );

  if (fields.length === 0) {
    return <p className="catalog-message">This shape has no object fields.</p>;
  }

  return (
    <div className="shape-fields">
      {fields.map((field, index) => (
        <div className="shape-field-row" key={index}>
          <label>
            Field
            <input
              disabled={readOnly}
              value={field.name}
              onChange={(event) => update(index, 'name', event.target.value)}
            />
          </label>
          <label>
            Type
            <select
              disabled={readOnly}
              value={field.type}
              onChange={(event) => update(index, 'type', event.target.value)}
            >
              {['string', 'number', 'integer', 'boolean'].map((type) => (
                <option key={type}>{type}</option>
              ))}
            </select>
          </label>
          <label>
            Allowed values
            <input
              disabled={readOnly}
              value={field.enum}
              placeholder="Optional, comma-separated"
              onChange={(event) => update(index, 'enum', event.target.value)}
            />
          </label>
          <label>
            Mutability
            <select
              disabled={readOnly}
              value={field.mutability}
              onChange={(event) =>
                update(index, 'mutability', event.target.value)
              }
            >
              <option value="mutable">Mutable</option>
              <option value="immutable">Immutable</option>
            </select>
          </label>
          <label className="shape-field-check">
            <input
              checked={field.required}
              disabled={readOnly}
              type="checkbox"
              onChange={(event) =>
                update(index, 'required', event.target.checked)
              }
            />
            Required
          </label>
          <label className="shape-field-check">
            <input
              checked={field.nullable}
              disabled={readOnly}
              type="checkbox"
              onChange={(event) =>
                update(index, 'nullable', event.target.checked)
              }
            />
            Nullable
          </label>
          {!readOnly && (
            <button
              className="technical-button technical-button-secondary shape-field-remove"
              type="button"
              aria-label={`Remove ${field.name || 'field'}`}
              onClick={() =>
                setFields((current) =>
                  current.filter((_, fieldIndex) => fieldIndex !== index),
                )
              }
            >
              REMOVE
            </button>
          )}
        </div>
      ))}
    </div>
  );
}

const STATUS_BACKGROUND_DEFAULT = '#FFFFFF';
const STATUS_DETAIL_DEFAULT = '#000000';
const STATUS_RECENT_COLORS_STORAGE_KEY = 'testarray.statusColorRecentColors';
const STATUS_PALETTE_HUES = [0, 30, 60, 120, 180, 210, 270, 330];
const STATUS_PALETTE_LIGHTNESS = [12, 22, 32, 42, 52, 62, 72, 82];
const HEX_COLOR_PATTERN = /^#[0-9A-F]{6}$/;

function readRecentStatusColors() {
  try {
    const stored = window.localStorage.getItem(STATUS_RECENT_COLORS_STORAGE_KEY);
    const colors = stored ? JSON.parse(stored) : [];
    return Array.isArray(colors)
      ? colors.filter(
          (color) => typeof color === 'string' && HEX_COLOR_PATTERN.test(color),
        ).slice(0, 8)
      : [];
  } catch {
    return [];
  }
}

function hslToHex(hue, saturation, lightness) {
  const chroma = (1 - Math.abs(2 * lightness - 1)) * saturation;
  const hueSection = hue / 60;
  const secondary = chroma * (1 - Math.abs((hueSection % 2) - 1));
  const match = lightness - chroma / 2;
  const [red, green, blue] =
    hueSection < 1
      ? [chroma, secondary, 0]
      : hueSection < 2
        ? [secondary, chroma, 0]
        : hueSection < 3
          ? [0, chroma, secondary]
          : hueSection < 4
            ? [0, secondary, chroma]
            : hueSection < 5
              ? [secondary, 0, chroma]
              : [chroma, 0, secondary];
  return `#${[red, green, blue]
    .map((channel) =>
      Math.round((channel + match) * 255)
        .toString(16)
        .padStart(2, '0'),
    )
    .join('')
    .toUpperCase()}`;
}

function hexToHsl(hex) {
  const [red, green, blue] = hex
    .slice(1)
    .match(/.{2}/g)
    .map((channel) => Number.parseInt(channel, 16) / 255);
  const maximum = Math.max(red, green, blue);
  const minimum = Math.min(red, green, blue);
  const difference = maximum - minimum;
  const lightness = (maximum + minimum) / 2;
  let hue = 0;
  let saturation = 0;
  if (difference !== 0) {
    saturation = difference / (1 - Math.abs(2 * lightness - 1));
    if (maximum === red) {
      hue = ((green - blue) / difference) % 6;
    } else if (maximum === green) {
      hue = (blue - red) / difference + 2;
    } else {
      hue = (red - green) / difference + 4;
    }
    hue *= 60;
    if (hue < 0) {
      hue += 360;
    }
  }
  return { hue, saturation, lightness };
}

function StatusColorPicker({
  label,
  value,
  onChange,
  recentColors,
  onColorSelected,
}) {
  const [open, setOpen] = useState(false);
  const [view, setView] = useState('palette');
  const [customLightness, setCustomLightness] = useState(50);
  const [customColor, setCustomColor] = useState(value);
  const [pickerPosition, setPickerPosition] = useState(null);

  const selectWheelColor = (event) => {
    const bounds = event.currentTarget.getBoundingClientRect();
    const x = event.clientX - bounds.left - bounds.width / 2;
    const y = event.clientY - bounds.top - bounds.height / 2;
    const radius = Math.min(
      1,
      Math.hypot(x, y) / (Math.min(bounds.width, bounds.height) / 2),
    );
    const hue = (Math.atan2(y, x) * 180 / Math.PI + 360 + 90) % 360;
    setCustomColor(hslToHex(hue, radius, customLightness / 100));
  };

  const applyColor = (color) => {
    onChange(color);
    onColorSelected(color);
    setOpen(false);
    setView('palette');
  };

  const openPicker = (event) => {
    if (open) {
      setOpen(false);
      return;
    }
    const triggerBounds = event.currentTarget.getBoundingClientRect();
    const dialogBounds = event.currentTarget.closest('.status-set-dialog')
      ?.getBoundingClientRect();
    const pickerWidth = Math.min(270, window.innerWidth - 24);
    setPickerPosition({
      left: Math.max(
        12,
        Math.min(triggerBounds.left, window.innerWidth - pickerWidth - 12),
      ),
      top: dialogBounds
        ? dialogBounds.top + dialogBounds.height / 2
        : window.innerHeight / 2,
    });
    setCustomColor(value);
    setCustomLightness(
      Math.min(85, Math.max(15, Math.round(hexToHsl(value).lightness * 100))),
    );
    setView('palette');
    setOpen(true);
  };

  return (
    <div className="status-color-control">
      <button
        className="status-color-trigger"
        type="button"
        aria-expanded={open}
        onClick={openPicker}
      >
        <span>{label}</span>
        <span
          className="status-color-preview"
          style={{
            backgroundColor: value,
            borderColor: label === 'BACKGROUND' ? '#7e878e' : value,
          }}
        />
        <code>{value}</code>
      </button>
      {open && pickerPosition && createPortal(
        <div
          className="status-color-picker"
          role="dialog"
          aria-label={`${label} color picker`}
          style={{
            left: pickerPosition.left,
            top: pickerPosition.top,
            transform: 'translateY(-50%)',
          }}
        >
          {view === 'palette' ? (
            <>
              {recentColors.length > 0 && (
                <div className="status-color-recent">
                  <span>RECENT</span>
                  <div>
                    {recentColors.map((color) => (
                      <button
                        className="status-color-swatch"
                        key={color}
                        type="button"
                        aria-label={`Use recent color ${color}`}
                        title={color}
                        style={{ backgroundColor: color }}
                        onClick={() => applyColor(color)}
                      />
                    ))}
                  </div>
                </div>
              )}
              <div className="status-color-palette" aria-label={`${label} color palette`}>
                {STATUS_PALETTE_LIGHTNESS.map((lightness, row) =>
                  STATUS_PALETTE_HUES.map((hue, column) => {
                    const color = hslToHex(hue, 1, lightness / 100);
                    return (
                      <button
                        className="status-color-swatch"
                        key={`${row}-${column}`}
                        type="button"
                        aria-label={`${label} color ${color}`}
                        title={color}
                        style={{ backgroundColor: color }}
                        onClick={() => applyColor(color)}
                      />
                    );
                  }),
                )}
              </div>
              <button
                className="status-color-custom-toggle"
                type="button"
                onClick={() => setView('wheel')}
              >
                CUSTOM COLOR WHEEL
              </button>
            </>
          ) : (
            <div className="status-custom-color">
              <button
                className="status-color-back"
                type="button"
                onClick={() => setView('palette')}
              >
                &lt; BACK TO PALETTE
              </button>
              <button
                type="button"
                className="status-color-wheel"
                aria-label="Choose a custom color from the color wheel"
                onClick={selectWheelColor}
              >
                {HEX_COLOR_PATTERN.test(customColor) && (
                  <span
                    className="status-color-wheel-marker"
                    style={{
                      backgroundColor: customColor,
                      left: `${50 + (hexToHsl(customColor).saturation * 50 * Math.sin(hexToHsl(customColor).hue * Math.PI / 180))}%`,
                      top: `${50 - (hexToHsl(customColor).saturation * 50 * Math.cos(hexToHsl(customColor).hue * Math.PI / 180))}%`,
                    }}
                  />
                )}
              </button>
              <label>
                BRIGHTNESS
                <input
                  type="range"
                  min="15"
                  max="85"
                  value={customLightness}
                  onChange={(event) => {
                    const lightness = Number(event.target.value);
                    setCustomLightness(lightness);
                    if (HEX_COLOR_PATTERN.test(customColor)) {
                      const { hue, saturation } = hexToHsl(customColor);
                      setCustomColor(
                        hslToHex(hue, saturation, lightness / 100),
                      );
                    }
                  }}
                />
              </label>
              <label className="status-custom-color-input">
                HEX COLOR
                <input
                  type="text"
                  value={customColor}
                  maxLength={7}
                  placeholder="#RRGGBB"
                  aria-label="Hex color value"
                  aria-invalid={!HEX_COLOR_PATTERN.test(customColor)}
                  onChange={(event) =>
                    setCustomColor(event.target.value.toUpperCase())
                  }
                />
              </label>
              <div className="status-custom-color-actions">
                <span>
                  <i
                    style={{
                      backgroundColor: HEX_COLOR_PATTERN.test(customColor)
                        ? customColor
                        : 'transparent',
                    }}
                  />
                  {customColor}
                </span>
                <button
                  className="technical-button"
                  type="button"
                  disabled={!HEX_COLOR_PATTERN.test(customColor)}
                  onClick={() => applyColor(customColor)}
                >
                  USE COLOR
                </button>
              </div>
            </div>
          )}
        </div>,
        document.body,
      )}
    </div>
  );
}

function StatusSetDialog({ onClose, onCreated }) {
  const [name, setName] = useState('');
  const [recentColors, setRecentColors] = useState(readRecentStatusColors);
  const [statuses, setStatuses] = useState([{
    name: '',
    description: '',
    background_color: STATUS_BACKGROUND_DEFAULT,
    detail_color: STATUS_DETAIL_DEFAULT,
  }]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const rememberStatusColor = (color) => {
    const updatedColors = [
      color,
      ...recentColors.filter((recentColor) => recentColor !== color),
    ].slice(0, 8);
    setRecentColors(updatedColors);
    try {
      window.localStorage.setItem(
        STATUS_RECENT_COLORS_STORAGE_KEY,
        JSON.stringify(updatedColors),
      );
    } catch (storageError) {
      console.error('Unable to save recent status colors locally.', storageError);
    }
  };

  const save = async () => {
    const cleanStatuses = statuses.map((status) => ({
      name: status.name.trim(),
      description: status.description.trim() || null,
      background_color: status.background_color,
      detail_color: status.detail_color,
    }));
    if (!name.trim() || cleanStatuses.some((status) => !status.name)) {
      setError('Enter a set name and a name for every status.');
      return;
    }
    if (new Set(cleanStatuses.map((status) => status.name)).size !== cleanStatuses.length) {
      setError('Status names must be unique within the set.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const response = await api.post('/status-sets', {
        name: name.trim(),
        statuses: cleanStatuses,
      });
      const first = response[0];
      if (!first?.status_set_id) {
        throw new Error('The API did not return the created status set.');
      }
      onCreated({
        id: first.status_set_id,
        name: first.status_set_name,
        statuses: response.map((item) => ({
          id: item.status_id,
          name: item.status_name,
          description: item.status_description,
          background_color: item.background_color,
          detail_color: item.detail_color,
        })),
      });
    } catch (requestError) {
      setError(requestError.message || 'Unable to create the status set.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="catalog-dialog-backdrop catalog-dialog-nested">
      <section className="catalog-dialog resource-dialog status-set-dialog" role="dialog" aria-modal="true" aria-labelledby="new-status-title">
        <header className="catalog-dialog-header">
          <div>
            <p className="eyebrow">TEST CATALOG / STATUSES</p>
            <h2 id="new-status-title">Create a status set</h2>
          </div>
          <button className="catalog-dialog-close" type="button" aria-label="Close" onClick={onClose}>
            <VscClose aria-hidden="true" />
          </button>
        </header>
        <div className="resource-dialog-content">
          <label className="wizard-field">
            Status-set name
            <input autoFocus value={name} onChange={(event) => setName(event.target.value)} />
          </label>
          <div className="extendable-rows">
            {statuses.map((status, index) => (
              <div className="status-row" key={index}>
                <label className="wizard-field">
                  Status name
                  <input
                    value={status.name}
                    style={{
                      backgroundColor:
                        status.background_color || STATUS_BACKGROUND_DEFAULT,
                      color: status.detail_color || STATUS_DETAIL_DEFAULT,
                      borderColor: status.detail_color || STATUS_DETAIL_DEFAULT,
                    }}
                    onChange={(event) =>
                      setStatuses((current) =>
                        current.map((item, itemIndex) =>
                          itemIndex === index ? { ...item, name: event.target.value } : item,
                        ),
                      )
                    }
                  />
                </label>
                <label className="wizard-field">
                  Description
                  <input
                    value={status.description}
                    onChange={(event) =>
                      setStatuses((current) =>
                        current.map((item, itemIndex) =>
                          itemIndex === index ? { ...item, description: event.target.value } : item,
                        ),
                      )
                    }
                  />
                </label>
                <StatusColorPicker
                  label="BACKGROUND"
                  value={status.background_color}
                  recentColors={recentColors}
                  onColorSelected={rememberStatusColor}
                  onChange={(background_color) =>
                    setStatuses((current) =>
                      current.map((item, itemIndex) =>
                        itemIndex === index
                          ? { ...item, background_color }
                          : item,
                      ),
                    )
                  }
                />
                <StatusColorPicker
                  label="DETAIL"
                  value={status.detail_color}
                  recentColors={recentColors}
                  onColorSelected={rememberStatusColor}
                  onChange={(detail_color) =>
                    setStatuses((current) =>
                      current.map((item, itemIndex) =>
                        itemIndex === index ? { ...item, detail_color } : item,
                      ),
                    )
                  }
                />
                <button
                  className="technical-button technical-button-secondary"
                  type="button"
                  disabled={statuses.length === 1}
                  onClick={() =>
                    setStatuses((current) =>
                      current.filter((_, itemIndex) => itemIndex !== index),
                    )
                  }
                >
                  REMOVE
                </button>
              </div>
            ))}
            <button
              className="technical-button technical-button-secondary"
              type="button"
              onClick={() =>
                setStatuses((current) => [
                  ...current,
                  {
                    name: '',
                    description: '',
                    background_color: STATUS_BACKGROUND_DEFAULT,
                    detail_color: STATUS_DETAIL_DEFAULT,
                  },
                ])
              }
            >
              <VscAdd aria-hidden="true" /> ADD STATUS
            </button>
          </div>
          {error && <p className="project-form-status error-message" role="alert">{error}</p>}
        </div>
        <footer className="case-dialog-actions project-form-actions">
          <button className="technical-button technical-button-secondary" disabled={saving} type="button" onClick={onClose}>CANCEL</button>
          <button className="technical-button" disabled={saving} type="button" onClick={save}>{saving ? 'WAIT...' : 'CREATE STATUS SET'}</button>
        </footer>
      </section>
    </div>
  );
}

function EnvironmentShapeDialog({ onClose, onCreated }) {
  const [fields, setFields] = useState([{
    name: '',
    type: 'string',
    nullable: false,
    required: true,
    mutability: 'immutable',
    enum: '',
  }]);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');

  const save = async () => {
    const named = fields.filter((field) => field.name.trim());
    if (named.length !== fields.length || named.length === 0) {
      setError('Give every field a name and add at least one field.');
      return;
    }
    if (new Set(named.map((field) => field.name.trim())).size !== named.length) {
      setError('Field names must be unique.');
      return;
    }
    const invalidEnum = named.some((field) => {
      if (!field.enum.trim()) {
        return false;
      }
      return field.enum.split(',').some((item) => {
        const value = item.trim();
        if (field.type === 'number' || field.type === 'integer') {
          const number = Number(value);
          return !value || !Number.isFinite(number) ||
            (field.type === 'integer' && !Number.isInteger(number));
        }
        return field.type === 'boolean' &&
          !['true', 'false'].includes(value.toLocaleLowerCase());
      });
    });
    if (invalidEnum) {
      setError('Allowed values must match the selected field type.');
      return;
    }
    setSaving(true);
    setError('');
    try {
      const response = await api.post('/environment-shapes', {
        environment_shape: shapeContract(fields),
      });
      if (!response[0]?.id) {
        throw new Error('The API did not return the created environment shape.');
      }
      onCreated(response[0]);
    } catch (requestError) {
      setError(requestError.message || 'Unable to create the environment shape.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="catalog-dialog-backdrop catalog-dialog-nested">
      <section className="catalog-dialog resource-dialog" role="dialog" aria-modal="true" aria-labelledby="new-shape-title">
        <header className="catalog-dialog-header">
          <div>
            <p className="eyebrow">TEST CATALOG / ENVIRONMENT</p>
            <h2 id="new-shape-title">Create an environment shape</h2>
          </div>
          <button className="catalog-dialog-close" type="button" aria-label="Close" onClick={onClose}>
            <VscClose aria-hidden="true" />
          </button>
        </header>
        <div className="resource-dialog-content">
          <p>Define the JSON Schema object fields using the form below.</p>
          <ShapeFields fields={fields} setFields={setFields} />
          <button
            className="technical-button technical-button-secondary"
            type="button"
            onClick={() =>
              setFields((current) => [...current, {
                name: '',
                type: 'string',
                nullable: false,
                required: false,
                mutability: 'mutable',
                enum: '',
              }])
            }
          >
            <VscAdd aria-hidden="true" /> ADD FIELD
          </button>
          {error && <p className="project-form-status error-message" role="alert">{error}</p>}
        </div>
        <footer className="case-dialog-actions project-form-actions">
          <button className="technical-button technical-button-secondary" disabled={saving} type="button" onClick={onClose}>CANCEL</button>
          <button className="technical-button" disabled={saving} type="button" onClick={save}>{saving ? 'WAIT...' : 'CREATE SHAPE'}</button>
        </footer>
      </section>
    </div>
  );
}

function CategoryStep({ categories, testSuiteId, onCategoryCreated, onNext }) {
  const listId = useId();
  const [search, setSearch] = useState('');
  const [selectedId, setSelectedId] = useState('');
  const [open, setOpen] = useState(false);
  const [activeIndex, setActiveIndex] = useState(-1);
  const [creating, setCreating] = useState(false);
  const [error, setError] = useState('');
  const selectRef = useRef(null);
  const closeSelect = useCallback(() => setOpen(false), []);
  useClickOutside(selectRef, open, closeSelect);

  const matches = useMemo(
    () => categories.filter((category) =>
      category.name.toLocaleLowerCase().includes(search.trim().toLocaleLowerCase()),
    ),
    [categories, search],
  );
  const selected = categories.find((category) => String(category.id) === selectedId);
  const exactMatch = categories.some(
    (category) =>
      category.name.toLocaleLowerCase() === search.trim().toLocaleLowerCase(),
  );

  const selectCategory = (category) => {
    setSelectedId(String(category.id));
    setSearch(category.name);
    setOpen(false);
    setActiveIndex(-1);
    setError('');
  };

  const createCategory = async () => {
    setCreating(true);
    setError('');
    try {
      const response = await api.post('/categories', [{
        test_suite_id: testSuiteId,
        name: search.trim(),
      }]);
      const category = response[0];
      if (!category?.id) {
        throw new Error('The API did not return the created category.');
      }
      onCategoryCreated(category);
      selectCategory(category);
    } catch (requestError) {
      setError(requestError.message || 'Unable to create the category.');
    } finally {
      setCreating(false);
    }
  };

  return (
    <div className="category-step">
      <div className="category-picker-row">
        <div
          className="search-select"
          ref={selectRef}
          onBlur={(event) => {
            if (!event.currentTarget.contains(event.relatedTarget)) {
              setOpen(false);
              setActiveIndex(-1);
            }
          }}
        >
          <label className="wizard-field">
            Category
            <input
              autoFocus
              role="combobox"
              aria-controls={listId}
              aria-autocomplete="list"
              aria-activedescendant={
                open && activeIndex >= 0
                  ? `${listId}-option-${activeIndex}`
                  : undefined
              }
              aria-expanded={open}
              autoComplete="off"
              placeholder="Search or type a category"
              value={search}
              onFocus={() => {
                setOpen(true);
                setActiveIndex(-1);
              }}
              onChange={(event) => {
                setSearch(event.target.value);
                setSelectedId('');
                setActiveIndex(-1);
                setOpen(true);
                setError('');
              }}
              onKeyDown={(event) => {
                if (event.key === 'Escape') {
                  setOpen(false);
                  setActiveIndex(-1);
                } else if (event.key === 'ArrowDown' && matches.length > 0) {
                  event.preventDefault();
                  setOpen(true);
                  setActiveIndex((current) =>
                    current < matches.length - 1 ? current + 1 : 0,
                  );
                } else if (event.key === 'ArrowUp' && matches.length > 0) {
                  event.preventDefault();
                  setOpen(true);
                  setActiveIndex((current) =>
                    current > 0 ? current - 1 : matches.length - 1,
                  );
                } else if (event.key === 'Enter' && open) {
                  const exact = categories.find(
                    (category) =>
                      category.name.toLocaleLowerCase() ===
                      search.trim().toLocaleLowerCase(),
                  );
                  const category =
                    activeIndex >= 0
                      ? matches[activeIndex]
                      : exact || (matches.length === 1 ? matches[0] : null);
                  if (category) {
                    event.preventDefault();
                    selectCategory(category);
                  }
                }
              }}
            />
          </label>
          {open && (
            <div className="search-select-options" id={listId} role="listbox">
              {matches.map((category, index) => (
                <button
                  key={category.id}
                  id={`${listId}-option-${index}`}
                  type="button"
                  role="option"
                  aria-selected={
                    activeIndex >= 0
                      ? activeIndex === index
                      : String(category.id) === selectedId
                  }
                  className={activeIndex === index ? 'active' : undefined}
                  onMouseDown={(event) => event.preventDefault()}
                  onClick={() => selectCategory(category)}
                >
                  {category.name}
                </button>
              ))}
              {matches.length === 0 && search.trim() && (
                <p className="search-select-empty">No matching category. Create it with the button.</p>
              )}
            </div>
          )}
        </div>
        <button
          className="technical-button"
          type="button"
          disabled={creating || (!selected && (exactMatch || !search.trim()))}
          onClick={selected ? () => onNext(selected) : createCategory}
        >
          {creating ? 'WAIT...' : selected ? 'NEXT' : 'ADD NEW'}
        </button>
      </div>
      {selected && <p className="created-record-label">Selected category: {selected.name}</p>}
      {error && <p className="project-form-status error-message" role="alert">{error}</p>}
    </div>
  );
}

function TestCaseCreationDialog({
  suite,
  onClose,
  onCreated,
  onCategoryCreated,
}) {
  const [step, setStep] = useState('category');
  const [categories, setCategories] = useState(suite.categories || []);
  const [statusSets, setStatusSets] = useState([]);
  const [shapes, setShapes] = useState([]);
  const [loadingOptions, setLoadingOptions] = useState(true);
  const [optionsError, setOptionsError] = useState('');
  const [optionsReloadKey, setOptionsReloadKey] = useState(0);
  const confirmedStatusSetsRef = useRef(new Map());
  const confirmedShapesRef = useRef(new Map());
  const [category, setCategory] = useState(null);
  const [name, setName] = useState('');
  const nameInputRef = useRef(null);
  const [description, setDescription] = useState('');
  const [steps, setSteps] = useState([{ id: 1, text: '', indent: 0 }]);
  const [markerStyles, setMarkerStyles] = useState({
    1: 'letters',
    2: 'bullets',
  });
  const [expectedResult, setExpectedResult] = useState('');
  const [statusSetId, setStatusSetId] = useState('');
  const [shapeId, setShapeId] = useState('');
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [savedMessage, setSavedMessage] = useState('');
  const [creatingStatus, setCreatingStatus] = useState(false);
  const [creatingShape, setCreatingShape] = useState(false);
  const mountedRef = useRef(false);
  const activeSuiteIdRef = useRef(suite.id);
  activeSuiteIdRef.current = suite.id;

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  useEffect(() => {
    let active = true;
    setLoadingOptions(true);
    setOptionsError('');
    Promise.all([
      loadPages('/status-sets/query'),
      loadPages('/environment-shapes/query'),
    ]).then(([nextStatusSets, nextShapes]) => {
      if (active) {
        setStatusSets(
          mergeOptionsById(
            nextStatusSets,
            [...confirmedStatusSetsRef.current.values()],
          ),
        );
        setShapes(
          mergeOptionsById(nextShapes, [...confirmedShapesRef.current.values()]),
        );
      }
    }).catch((loadError) => {
      if (active) {
        setOptionsError(loadError.message || 'Unable to load status sets and shapes.');
      }
    }).finally(() => {
      if (active) {
        setLoadingOptions(false);
      }
    });
    return () => {
      active = false;
    };
  }, [optionsReloadKey]);

  const selectedShape = shapes.find((shape) => String(shape.id) === shapeId);
  const selectedShapeFields = useMemo(
    () => shapeFields(selectedShape?.environment_shape),
    [selectedShape],
  );

  const createCase = async (addAnother = false) => {
    if (!name.trim()) {
      setError('Enter a test-case name.');
      return;
    }
    if (!statusSetId) {
      setError('Select or create a status set.');
      return;
    }
    setSaving(true);
    setError('');
    const requestSuiteId = suite.id;
    try {
      const serializedSteps = serializeSteps(steps, markerStyles);
      const response = await api.post('/test-cases', [{
        category_id: category.id,
        status_set_id: Number(statusSetId),
        initial_version: {
          name: name.trim(),
          description: description.trim() || null,
          steps: serializedSteps || null,
          expected_result: expectedResult.trim() || null,
          environment_shape_id: shapeId ? Number(shapeId) : null,
        },
      }]);
      const testCase = Array.isArray(response) ? response[0] : null;
      if (!Array.isArray(response) || response.length !== 1 || !testCase?.id) {
        throw new Error('The API did not return the created test case.');
      }
      if (!mountedRef.current || activeSuiteIdRef.current !== requestSuiteId) {
        return;
      }
      onCreated(testCase, { addAnother });
      if (addAnother) {
        setName('');
        setDescription('');
        setSteps([{ id: 1, text: '', indent: 0 }]);
        setExpectedResult('');
        setError('');
        setSavedMessage(
          `Created "${testCase.tip_version?.name || name.trim()}". Add the next case in ${category.name}.`,
        );
        window.requestAnimationFrame(() => nameInputRef.current?.focus());
      }
    } catch (requestError) {
      setError(requestError.message || 'Unable to create the test case.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="catalog-dialog-backdrop">
      <section className="catalog-dialog create-case-dialog" role="dialog" aria-modal="true" aria-labelledby="create-case-dialog-title">
        <header className="catalog-dialog-header">
          <div>
            <p className="eyebrow">{suite.name} / NEW TEST CASE</p>
            <h2 id="create-case-dialog-title">{step === 'category' ? 'Choose a category' : 'Test case details'}</h2>
            <p>{step === 'category' ? 'Choose an existing category or create one for this suite.' : `Category: ${category?.name}`}</p>
          </div>
          <button className="catalog-dialog-close" type="button" aria-label="Close test case dialog" disabled={saving} onClick={onClose}>
            <VscClose aria-hidden="true" />
          </button>
        </header>
        {step === 'category' ? (
          <div className="case-dialog-content">
            <CategoryStep
              categories={categories}
              testSuiteId={suite.id}
              onCategoryCreated={(created) => {
                setCategories((current) =>
                  current.some((item) => item.id === created.id)
                    ? current
                    : [...current, created],
                );
                onCategoryCreated(created);
              }}
              onNext={(selected) => {
                setCategory(selected);
                setSavedMessage('');
                setStep('details');
              }}
            />
          </div>
        ) : (
          <div className="case-dialog-content case-wizard-fields">
            <label className="wizard-field">
              Test case name
              <input
                ref={nameInputRef}
                autoFocus
                maxLength={255}
                value={name}
                onChange={(event) => {
                  setName(event.target.value);
                  setSavedMessage('');
                }}
              />
            </label>
            <label className="wizard-field">
              Description
              <textarea value={description} onChange={(event) => setDescription(event.target.value)} />
            </label>
            <StepListEditor
              steps={steps}
              setSteps={setSteps}
              markerStyles={markerStyles}
              setMarkerStyles={setMarkerStyles}
            />
            <label className="wizard-field">
              Expected result
              <textarea value={expectedResult} onChange={(event) => setExpectedResult(event.target.value)} />
            </label>
            {loadingOptions && <p className="catalog-message">Loading statuses and environment shapes...</p>}
            {optionsError && (
              <div className="catalog-error" role="alert">
                <p>{optionsError}</p>
                <button
                  className="technical-button technical-button-secondary"
                  type="button"
                  onClick={() => setOptionsReloadKey((key) => key + 1)}
                >
                  RETRY
                </button>
              </div>
            )}
            <div className="resource-picker-row">
              <SearchSelect
                label="Status set"
                options={statusSets.map((item) => ({
                  id: item.id,
                  label: item.name,
                  description: item.statuses.map((status) => status.name).join(' · '),
                }))}
                value={statusSetId}
                onChange={setStatusSetId}
                placeholder="Search status sets"
              />
              <button
                className="technical-button technical-button-icon"
                type="button"
                aria-label="Create status set"
                title="Create status set"
                onClick={() => setCreatingStatus(true)}
              >
                <VscAdd aria-hidden="true" />
              </button>
            </div>
            {statusSetId && (
              <div className="selected-resource-preview">
                <strong>Statuses</strong>
                <ul>
                  {statusSets.find((item) => String(item.id) === statusSetId)?.statuses.map((status) => (
                    <li key={status.id}>
                      <span
                        className="status-preview-badge"
                        style={{
                          backgroundColor:
                            status.background_color || STATUS_BACKGROUND_DEFAULT,
                          color: status.detail_color || STATUS_DETAIL_DEFAULT,
                          borderColor:
                            status.detail_color || STATUS_DETAIL_DEFAULT,
                        }}
                      >
                        {status.name}
                      </span>
                      {status.description ? ` — ${status.description}` : ''}
                    </li>
                  ))}
                </ul>
              </div>
            )}
            <div className="resource-picker-row">
              <SearchSelect
                label="Environment shape (optional)"
                options={shapes.map((item) => ({
                  id: item.id,
                  label: `Shape #${item.id}`,
                  description: Object.keys(item.environment_shape.properties || {}).join(' · '),
                }))}
                value={shapeId}
                onChange={setShapeId}
                placeholder="Search environment shapes"
                allowNone
              />
              <button
                className="technical-button technical-button-icon"
                type="button"
                aria-label="Create environment shape"
                title="Create environment shape"
                onClick={() => setCreatingShape(true)}
              >
                <VscAdd aria-hidden="true" />
              </button>
            </div>
            {selectedShape && (
              <div className="selected-resource-preview">
                <strong>Environment fields</strong>
                <ShapeFields fields={selectedShapeFields} setFields={() => {}} readOnly />
              </div>
            )}
            {error && <p className="project-form-status error-message" role="alert">{error}</p>}
            {savedMessage && (
              <p className="case-created-message" role="status">{savedMessage}</p>
            )}
          </div>
        )}
        <footer className="case-dialog-actions project-form-actions">
          {step === 'details' && (
            <button
              className="technical-button technical-button-secondary"
              type="button"
              disabled={saving}
              onClick={() => {
                setStep('category');
                setError('');
                setSavedMessage('');
              }}
            >
              BACK
            </button>
          )}
          <button className="technical-button technical-button-secondary" type="button" disabled={saving} onClick={onClose}>CANCEL</button>
          {step === 'details' && (
            <>
              <button
                className="technical-button technical-button-secondary"
                type="button"
                disabled={saving || loadingOptions}
                onClick={() => createCase(true)}
              >
                {saving ? 'SAVING...' : 'CREATE & ADD ANOTHER'}
              </button>
              <button className="technical-button" type="button" disabled={saving || loadingOptions} onClick={() => createCase(false)}>
                {saving ? 'SAVING...' : 'CREATE TEST CASE'}
              </button>
            </>
          )}
        </footer>
      </section>
      {creatingStatus && (
        <StatusSetDialog
          onClose={() => setCreatingStatus(false)}
          onCreated={(created) => {
            confirmedStatusSetsRef.current.set(String(created.id), created);
            setStatusSets((current) => mergeOptionsById(current, [created]));
            setStatusSetId(String(created.id));
            setCreatingStatus(false);
          }}
        />
      )}
      {creatingShape && (
        <EnvironmentShapeDialog
          onClose={() => setCreatingShape(false)}
          onCreated={(created) => {
            confirmedShapesRef.current.set(String(created.id), created);
            setShapes((current) => mergeOptionsById(current, [created]));
            setShapeId(String(created.id));
            setCreatingShape(false);
          }}
        />
      )}
    </div>
  );
}

export function CatalogResourceDialog({ kind, onClose, onCreated }) {
  if (kind === 'status-set') {
    return <StatusSetDialog onClose={onClose} onCreated={onCreated} />;
  }
  if (kind === 'environment-shape') {
    return <EnvironmentShapeDialog onClose={onClose} onCreated={onCreated} />;
  }
  return null;
}

export default TestCaseCreationDialog;
