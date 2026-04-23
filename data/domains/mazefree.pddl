(define (domain mazefree)

  (:requirements :typing :negative-preconditions)

  (:types position)

  (:predicates (connected ?p1 - position ?p2 - position)
               (at ?p - position)
               (free ?p - position)    
   )

(:action move
     :parameters (?from ?to - position)
     :precondition (and (connected ?from ?to)
			             (at ?from)
                   (free ?to))
     :effect (and 
                (at ?to) 
                (not (at ?from)))
  )
)