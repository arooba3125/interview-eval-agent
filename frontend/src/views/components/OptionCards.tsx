import type { Option } from "../../domain/options"; // load the type Option from our own "options" file

interface Props<T extends string> { // what this part needs
  name: string; // the name of the group
  legend: string; // its heading
  options: Option<T>[]; // the choices
  value: T | ""; // the chosen value
  onChange: (value: T) => void; // runs when the user chooses
  error?: string; // the error text
} // end of Props

/** A radio group drawn as cards. Native radios keep arrow-key navigation. */
export default function OptionCards<T extends string>({ name, legend, options, value, onChange, error }: Props<T>) { // a group of cards; only one can be chosen
  const errorId = `${name}-error`; // the id of the error text
  return ( // return what to show on screen
    <fieldset className={`field option-cards${error ? " field--invalid" : ""}`} aria-describedby={error ? errorId : undefined}>{/* the group */}
      <legend className="field__label">{/* the heading */}
        {legend} <span className="required" aria-hidden="true">*</span>{/* with a star, because it is needed */}
      </legend>{/* end of the "field__label" part */}
      <div className="option-cards__grid">{/* the cards side by side */}
        {options.map((o) => ( // go through the choices
          <label key={o.value} className={`option-card${value === o.value ? " option-card--selected" : ""}`}>{/* one card */}
            <input // an input field
              id={`${name}-${o.value}`} // its id
              type="radio" // only one can be chosen
              name={name} // the same name for the whole group
              value={o.value} // the value of this card
              checked={value === o.value} // is it the chosen one?
              onChange={() => onChange(o.value)} // tell the page about the choice
              aria-invalid={!!error} // tell screen readers about an error
              required // one must be chosen
            />{/* end of this input element */}
            <span className="option-card__label">{o.label}</span>{/* the name of the choice */}
            <span className="option-card__desc">{o.description}</span>{/* the explanation */}
          </label> // end of this label element
        ))}{/* end of this list */}
      </div>{/* end of the "option-cards__grid" part */}
      {error && ( // is there an error?
        <p className="field__error" id={errorId}>{/* the line for the error */}
          {error}{/* the error text */}
        </p> // end of the "field__error" part
      )}{/* end of this optional part */}
    </fieldset> // end of this fieldset element
  ); // end of the returned result
} // end of OptionCards function
