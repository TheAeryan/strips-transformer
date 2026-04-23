

(define (problem BW-rand-7)
(:domain blocksworld)

(:objects b1 b2 b3 b4 b5 b6 b7  - block)

(:init
(handempty)
(ontable b1)
(ontable b2)
(on b3 b1)
(on b4 b7)
(on b5 b2)
(on b6 b4)
(ontable b7)
(clear b3)
(clear b5)
(clear b6)
)

(:goal
(and
(on b2 b4)
(on b3 b1)
(on b4 b3)
(on b5 b7)
(on b6 b2))
)
)


